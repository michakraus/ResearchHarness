# Known issues

### K13 · A `write` path in a header nested twice passes the oh-my-pi path guard.

- location: `hooks/guard/frontends/omp.py` `def write_path(`
- evidence: oh-my-pi's `write` tool unwraps a hashline header twice (`Zje` in `execute`, and again
  in `SL` when it resolves the path), so `{"path": "[[~/.omp/agent/config.yml]]"}` writes
  `~/.omp/agent/config.yml`. `write_path` unwraps once, and the guard checks
  `[~/.omp/agent/config.yml]` as a relative path, which no rule matches. The same holds for
  `[[~/.claude/hooks/gh-api-writes.py#1A2B]#1A2B]`. The user decided to land the guard with this
  gap, for oh-my-pi under the sandbox launcher. The launcher `sandbox/agentbox` runs the whole
  oh-my-pi process under srt, so its `write` tool too. The srt file of oh-my-pi denies writes to
  `~/.omp/agent/config.yml` (`sandbox/policy.toml` `deny_write = ["~/.omp/agent/config.yml"`) and
  allows none below `~/.claude/hooks`; the probes W10 and W2 of `scripts/probe-agentbox.py` try
  the two places. On macOS the guard refuses every call of an oh-my-pi session started without
  the launcher (`hooks/guard/launcher.py`); on Linux such a session has only the guard, and the
  gap is open there.
- kind: defect
- found: 2026-10-06

### K14 · The oh-my-pi path guard misreads a chained `cd`.

- location: `hooks/guard/path_list.py` `def cd_words(`
- evidence: from a subdirectory of `~/Research`, the guard (`--from omp`) passes
  `cd .. && cd .. && cat .netrc` and `cd .. && cat ../.netrc`: each `cd` target and each later word
  resolves against the session's directory, not against the directory that the earlier `cd` set.
  Each command reads `~/.netrc`. No `bash.patterns` rule allows a bare `cd` segment, so an
  interactive run asks. The user decided to land the guard with this gap, as for K13. The guard
  refuses `cd >/dev/null && cat .netrc`, `cd 2>/dev/null; cat .netrc`, `X=1 cd && cat .netrc` and
  `time cd; cat .netrc` from `~/Research`.
- kind: defect
- found: 2026-10-06

### K88 · The Antigravity guard applies no Bash rule to a command whose program a variable or a substitution names.

- location: `hooks/guard/path_list.py` `def segment_words(`
- evidence: the guard matches the template's Bash denies and asks on the words of each segment,
  with quotes, ANSI-C and locale quotes and the scripts of `sh -c`, `bash -c`, `zsh -c` and `eval`
  read, and does not run the shell's other expansions. On a fixture home it answers `deny` to
  `git push --force origin x` and to `bash -c 'git push --force origin x'`, and `ask` to
  `g=git; $g push --force origin x`, which runs the same push. In the desktop app, which reads no
  `permissions`, such a push then runs unless the app's own settings refuse it. The user decided
  to land the guard with this limit of a text-pattern rule; the sandbox stays the containment.
- kind: defect
- found: 2026-10-23

### K92 · The path check of the Antigravity guard reads no substitution.

- location: `hooks/guard/path_list.py` `def command_words(`
- evidence: `command_words()` reads the words of the line, with the scripts of `sh -c`, `bash -c`
  and `eval` read, and runs no expansion. On a fixture home the guard answers `deny` to
  `cat ~/.netrc` and to `sh -c "cat ~/.config/gh/hosts.yml"`, and `ask` to
  `cat $(printf ~/.ne)trc`, which reads the denied file.
- kind: defect
- found: 2026-10-23, PR #76; the same class as K88

### K22 · Under OpenCode, a verify critic carries the round-1 rule of the council.

- location: `lib/harness/frontends.py` `def council_rule(`
- evidence: `preamble` adds "Round 1 has three critics here, `1a`, `1b` and `1c` … your probe
  directory is `round-1a/`, `round-1b/` or `round-1c/`" to the agent that a council is keyed on.
  The council of `examples/models.toml` and the draft `models.toml` is keyed on `julia-critic`,
  which OpenCode's copy of the `build-part` skill also spawns alone for a verify round, so the
  rendered verify critic gets the round-1 rule with no condition. OpenCode is not in use; part W3
  of the agent configuration plan fixes it. A fix changes the preamble and the fixtures in
  `adapters/opencode/fixtures/expected/`.
- kind: defect
- found: 2026-10-08

### K28 · A `file://~/…` path passes the `edit` and `ask` lists of the oh-my-pi path guard.

- location: `hooks/guard/frontends/omp.py` `def file_url(`
- evidence: `file_url` decodes a `file://` URL as Node's `fileURLToPath` does, which reads `~` in
  `file://~/.claude/hooks/x.py` as a host and gives no path. The guard then checks the URL as
  written, as a path relative to the working directory, and no rule matches it. So
  `write {"path": "file://~/.claude/hooks/x.py"}` passes the `edit` list, and
  `write {"path": "file://~/.claude/workflows/w.js"}` passes the `ask` list; each should block.
  Reproducer: the probe cases of `.scratch/critic/Harness-L/edges2.py` in the research root, which
  report 2 wrong. Whether oh-my-pi itself resolves `file://~` to the home directory is not
  verified.
- kind: defect
- found: 2026-10-09

### K36 · A whole-history gitleaks scan is red until the history is rewritten.

- location: `.github/workflows/test.yml` `range="$GITHUB_SHA"`
- evidence: the root commit `a78062a` holds 166 `home-path` findings. The `leaks` job scans the
  whole history on a `workflow_dispatch` on `main`, on a forced push to `main` (the `before`
  SHA is not in the clone), and on a new `main` on a remote, and each of these runs is red until
  the history is rewritten.
- kind: defect
- found: 2026-10-09

### K37 · `useDefault = true` brings gitleaks' default global path allowlists into `.gitleaks.toml`.

- location: `.gitleaks.toml` `useDefault = true`
- evidence: gitleaks' default configuration allows some paths for every rule, `.svg` files
  among them. A home path `/Users/<name>` in an `.svg` file passes both gitleaks checks of the
  pre-push hook (the fixture case `svg` of the critic of part E2, round 1b).
- kind: defect
- found: 2026-10-09

### K38 · `gitleaks git` exits 0 on a `--log-opts` range that it cannot read.

- location: `.github/workflows/test.yml` `--log-opts="$range"`, `.githooks/pre-push`
  `f"--log-opts={commit_range}"`
- evidence: `gitleaks git --log-opts=<a range it cannot read>` prints `fatal: Invalid revision
  range` and still exits 0 with "no leaks found". Both `gitleaks git` calls, of the CI step
  *gitleaks over the pushed range* and of the pre-push hook, rely on its status. The CI step
  fails anyway, through the next line, `git log --format=%B "$range" | gitleaks stdin`, under
  `set -o pipefail`. The hook's range `<sha> --not --remotes=origin` is always readable.
- kind: defect, upstream behaviour
- found: 2026-10-09, by the critic of part E3

### K71 · The PATH check of the units does not place a session's working directory, which the live sandbox lets the session write.

- location: `lib/harness/units.py` `def session_dirs(`
- evidence: Claude Code's sandbox lets a session write its working directory, which no entry of
  `sandbox.filesystem.allowWrite` of `settings/settings.proposal.json` names. `path_problems`
  fails a `PATH` element at or below `$TMPDIR`, `/var/folders` or `/private/var/folders`, but a
  working directory has no fixed value, so an element below a directory where a session may start,
  outside every `allowWrite` entry and in no `denyWrite` entry, passes the check. No unit's `PATH`
  holds such a directory. The user decided to keep it a recorded limit.
- kind: defect
- found: 2026-10-12, the critic of part D2

### K69 · No case shows a stray settings path with a lone surrogate.

- location: `adapters/claude/adapter.py` `def stray_warnings(`
- evidence: `stray_warnings` escapes each whole line, so a lone surrogate in the path is escaped
  as one in the rule is. A case cannot make such a path on macOS: APFS refuses a name that is not
  UTF-8 (`OSError: [Errno 92] Illegal byte sequence`). The rule case in
  `install_cases.target_cases` covers the escape.
- kind: not verified
- found: 2026-10-15, the critic of publish part P1

### K72 · The named-colour scan of `docs:check` passes a colour inside a longer string.

- location: `docs/scripts/check-site.mjs` `const colourIn = (line) => {`
- evidence: `colourIn` refuses a CSS named colour only as a whole quoted string or after `fill`,
  `stroke` or `color`. With `const B = { border: '1px solid red' }` or
  `<rect style="background: red" />` in a file of `docs/.vitepress/theme/figures/`,
  `node scripts/check-site.mjs` exits 0.
- kind: defect
- found: 2026-10-16, the critic of publish part P5

### K73 · A public file cites a task file that the repository does not hold.

- location: `adapters/opencode/opencode.jsonc` `See Tasks/Migrate the Claude Code project memory.md.`
- evidence: `adapters/opencode/opencode.jsonc`
  `See Tasks/Migrate the Claude Code project memory.md.` cites `Tasks/Migrate the Claude Code
  project memory.md`; `git ls-files` lists no `Tasks/` file. A reader of the public repository
  cannot open it. The harness's own `Tasks/` convention (`Tasks/CLAUDE.md`,
  `Board.base`, the test fixtures) is not such a citation.
- kind: docs
- found: 2026-10-16, the builder of publish part P6

### K74 · `mutate.jl --warm` is unsound for a mutant that changes a method signature.

- location: `scripts/mutate-worker.jl` `BASELINE FAIL $bad fails after the mutant`
- evidence: a warm worker restores a mutant by re-`include`ing the file, and an `include` cannot
  remove a method that the previous copy defined. Measured on part L-a of the solver package
  (2026-10-16, Julia 1.13.2, `MUTATE_WARM_MIN=100`): the narrowing mutant `N5` — `buffer`'s value
  method narrowed from `StaticArray` to `StaticVector` — read `SURVIVED` in the warm run and
  `CAUGHT` in a single-mutant cold run of the same list and the same units; the widening mutant
  `V1` left a live method after its restore, so the worker's final baseline failed and 31 of 32
  mutants read `UNKNOWN` (`1 CAUGHT, 0 SURVIVED, 31 UNKNOWN, 0 INVALID, of 32`). A cold run of the
  same list on the same tree gives 32 CAUGHT, 0 SURVIVED. The warm mode's own note in
  `build-part/evidence.md` already sends a survivor to a cold re-run; a *signature* mutant needs
  the cold run for every verdict, not only for a survivor.
- kind: defect
- found: 2026-10-16, the fix builder of part L-a of the solver package

### K75 · A `~` with no `/` after it passes the oh-my-pi path guard.

- location: `hooks/guard/path_list.py` `def expanded(`
- evidence: `expanded()` reads `~.netrc` as the home of a user `.netrc`, finds none, and the guard
  joins the path to the working directory. So `read {"path": "~.netrc"}` and
  `read {"path": ":~.netrc"}` from `~/Research` pass the guard, as `~/Research/~.netrc`, while the
  path utilities of oh-my-pi 18.11.1 map `~foo` to `$HOME/foo`. That the `read` tool resolves
  its path through that function is not verified. Reproducer: the probe cases of
  `.scratch/critic/Harness-P7/edges.py` in the research root, run on a copy of the checkout.
- kind: defect
- found: 2026-10-16, the critic of publish part P7

### K76 · Under OpenCode v2 an agent with `bash: deny` still has the `execute` tool, and no probe shows that a `permission` rule binds a tool called inside it.

- location: `adapters/opencode/adapter.py` `emitted.setdefault(payload, []).append(("*", action))`
- evidence: v2 (2.0.30) gives an agent the `execute` tool of Code Mode. In a decoy probe of
  2026-10-16, agents with `bash`, `edit`, `task`, `webfetch` and `websearch` denied still had it.
  Its catalog listed 14 of Kaimon's 33 MCP tools, and `search` inside `execute` finds the rest. The
  generated block has no rule that names `execute`. No probe called it, so whether a `kaimon_*`,
  `read` or `external_directory` rule applies to a call inside `execute` is not measured.
- kind: not verified
- found: 2026-10-16, the `read` deny decoy probe

### K77 · Under OpenCode v2 no rule of the generated block stops the `read` tool on a credential file inside the session's project root.

- location: `adapters/opencode/adapter.py` `rule denies every other path`
- evidence: v2 (2.0.30) binds a `read` deny only in project-relative form: an absolute or `~/`
  pattern, in an agent or in `opencode.jsonc`, did not stop the `read` tool on a decoy in decoy
  probes of 2026-10-16, and a project-relative one did. The credential denies are absolute, so
  `external_directory` with `"*": "deny"` is what refuses them, and it consults only a path outside
  the project root. A session whose project root holds the file, for example one started in the
  home directory outside any git repository, meets neither rule. Not probed.
- kind: not verified
- found: 2026-10-16, the `read` deny decoy probe

### K78 · Under OpenCode v2 a `**/` `edit` deny probably does not stop the `edit` tool on a file in the project root.

- location: `adapters/opencode/adapter.py` `def collect_rules(`
- evidence: v2 (2.0.30) matches a `read` pattern against the path relative to the project root,
  with `*` crossing `/` and both ends anchored: `**/*.pem` did not stop a read of `x.pem` in the
  root, and its root form `*.pem` did, in decoy probes of 2026-10-16. `with_root_forms` adds the
  root form to the `read` rules only, so the `edit` denies `**/.git/**`, `**/.mcp.json`,
  `**/.claude/settings.json` and `**/.claude/settings.local.json` have none
  (`adapters/opencode/opencode.jsonc` `"**/.claude/settings.json": "deny"` and the three lines after
  it), and `.git/` and `.mcp.json` of the project root
  are the cases that matter. That the `edit` tool uses the same match is not probed. A root form
  `.git/**` must also not stop an edit that a session needs.
- kind: not verified
- found: 2026-10-16, the `read` deny decoy probe

### K79 · `harness render` reads a relative template path from the working directory, and a missing template ends in a traceback with exit 1.

- location: `lib/harness/profile.py` `def render_file(`
- evidence: `render_file` opens `pathlib.Path(path)`, so `harness render systemd/kaimon.service`
  run outside the checkout prints `FileNotFoundError: [Errno 2] No such file or directory:
  'systemd/kaimon.service'` and exits 1: `cmd_render` (`lib/harness/profile.py` `def cmd_render(`)
  catches nothing, and `main` in `lib/harness/cli.py` catches only `HarnessError`. The verb
  contract of `harness --help` gives exit 1 to a dry run with something to change and exit 2 to a
  usage error or a failure. A redirect of the output leaves an empty file in place of the unit.
  `docs/src/components/other.md` `harness render systemd/<name>` gives the same relative form,
  with no working directory.
- kind: defect
- found: 2026-10-19

### K80 · A profile with no `home` key, loaded with `HOME` set to the empty string, gets `home = "/"`.

- location: `lib/harness/profile.py` `def expand_home(`
- evidence: `expand_home` takes the default of `home` from `pathlib.Path.home()`, which gives
  `/` for an empty `HOME`, and `/` is an absolute path, so the profile loads and a `~/…` value
  loses its home directory. A profile of the required keys with `tree_agents = "~/a"`, loaded
  with `HOME=""`, gives `home` `/` and `tree_agents` `/a`, with no error.
- kind: defect
- found: 2026-10-20

### K81 · The `home-path` rule of `.gitleaks.toml` finds a macOS home path but no Linux home path.

- location: `.gitleaks.toml` `regex = '''(?:/Users|/home)/`
- evidence: the regex names both `/Users` and `/home`, but with gitleaks 8.30.1 and this config,
  `gitleaks dir` over a one-line file `/Users/<name>/x` reports `leaks found: 1`, and over a
  one-line file `/home/<name>/x` reports `no leaks found` (with the same user name in both). So
  the Linux branch of the rule finds nothing. The CI step *gitleaks over the templates rendered
  with examples/profile.toml* renders under the runner's Linux home directory, so this step finds
  no home path in the renders.
- kind: defect
- found: 2026-10-20

### K82 · `harness doctor` reads an unreadable `unprivileged_userns_clone` as absent.

- location: `lib/harness/doctor.py` `def read(path):`
- evidence: `read()` returns None on any `OSError`, a `PermissionError` too, and `namespaces()`
  (`lib/harness/doctor.py` `def namespaces(self):`) reads None as a missing key. So a file that
  holds `0` and cannot be read gives `PASS  userns clone  absent: no limit`, not the `FAIL` of a
  file that holds `0`. procfs makes the file mode 0644, so no real machine is known to give this
  input.
- kind: defect
- found: 2026-10-20

### K83 · `harness doctor` counts a pre-release as its release.

- location: `lib/harness/doctor.py` `VERSION = re.compile(`
- evidence: `VERSION` reads the numbers only, and `tool()` (`lib/harness/doctor.py`
  `def tool(self, name: str, command: str`) compares them with the minimum.
  `meets(numbers_of('julia version 1.13.0-rc1'), ('1.13',))` and
  `meets(numbers_of('8.21.0-rc1'), ('8.21',))` both give `True`, so a release candidate passes
  Julia ≥ 1.13 and gitleaks ≥ 8.21.
- kind: defect
- found: 2026-10-20

### K84 · No branch case of the pre-push hook has a stub chezmoi on its `PATH`.

- location: `lib/harness/profile.py` `def prepush_branch_cases(`
- evidence: `prepush_branch_cases` puts no `chezmoi` on the `PATH` of its cases. So a hook that
  moves the kit step above the branch exit at `.githooks/pre-push`
  `say("pre-push: no commit pushed to main;` passes every case. A removed `exit 0` is still
  caught, because the stub suite prints "the suite ran" (`lib/harness/profile.py`
  `print('the suite ran'); sys.exit(1)`, `lib/harness/profile.py` `"the suite ran" not in text`).
- kind: missing test
- found: #67

### K85 · With chezmoi and without shellcheck, the pre-push hook refuses a push to `main` while its own shellcheck step prints `skip`.

- location: `.githooks/pre-push` `def run_kit_tests(`
- evidence: with chezmoi and without shellcheck, the kit tests exit 1 with "<test>: shellcheck is
  not on the PATH" (`examples/dotfiles/tests/update-check.py`
  `print(f"update-check: {tool} is not on the PATH")`, `examples/dotfiles/tests/check-check.py`
  `print(f"check-check: {tool} is not on the PATH")`, `examples/dotfiles/tests/driver-check.py`
  `label="shellcheck is on the PATH"`).
  The hook then refuses the push, but its own shellcheck step prints `skip`. This is what clause 8
  of the kit's update path and K8 of the kit's plan ("The kit's tests run in a CI job of their
  own") decide. The other choice is a K8 change for the user.
- kind: defect
- found: #67

### K86 · A `signing_key` that is not a string stops the render of `dotfiles-merge`.

- location: `examples/dotfiles/dot_local/bin/executable_dotfiles-merge.tmpl`
  `get $host "signing_key" | shellQuote`
- evidence: the template pipes `get $host "signing_key"` into `shellQuote`. With chezmoi 2.73.2,
  a `.chezmoidata` file `signing_key = 5` and the template `{{ .signing_key | shellQuote }}` give
  `wrong type for value; expected string; got int64`, and exit 1.
- kind: found late
- found: #67

### K95 · The worktree rule of the Antigravity agents matches only `isolation: worktree`, with or without double quotes.

- location: `adapters/antigravity/adapter.py` `re.search(r'isolation: "?worktree', body)`
- evidence: `under_antigravity` uses the worktree rule when the frontmatter has `isolation:
  worktree` or the body matches `isolation: "?worktree`. `re.search(r'isolation: "?worktree', s)`
  is true for `isolation: worktree` and `isolation: "worktree"`, and false for
  `isolation: 'worktree'`, `isolation:worktree`, `"isolation": "worktree"` and the prose
  "worktree isolation". No agent of `agents/` uses one of the four missed forms, so no rendered
  agent changes.
- kind: defect
- found: #78

### K96 · The worktree rule of the OpenCode and oh-my-pi agents fires on the bare word `isolation`.

- location: `adapters/omp/adapter.py` `or "isolation" in body),`
- evidence: `"isolation" in body` is true for any body that holds the word, so an agent that says
  "the caller spawned you without isolation" (`agents/julia-builder.md`
  `the caller spawned you without isolation`) gets the worktree rule of its "Under OpenCode" or
  "Under oh-my-pi" section. The same test is at `adapters/omp/adapter.py`
  `or "isolation" in fm.body` and `adapters/opencode/adapter.py` `or "isolation" in body),`.
- kind: defect
- found: #78

### K97 · The OpenCode skill rule says "Claude Code loads them for you" for a single skill.

- location: `adapters/opencode/UNDER-OPENCODE.md` `Claude Code loads them for you`
- evidence: the rule writes "Claude Code loads them for you" whatever the number of skills.
  `adapters/opencode/fixtures/expected/judge.md` `Claude Code loads them for you` shows it for the
  one skill `which-model`.
- kind: docs
- found: #78

### K98 · `gh pr review` from an Antigravity subagent may need a permission prompt.

- location: `agents/julia-pr-reviewer.md` `gh pr review <n> --comment --body-file <f>`
- evidence: `julia-pr-reviewer` posts its review with `gh pr review <n> --comment --body-file <f>`.
  `julia-pr-shepherd` spawns it (`agents/julia-pr-shepherd.md`
  `in the foreground, with the repository, the PR number and the`) and posts with `gh pr comment`
  itself (`agents/julia-pr-shepherd.md` `gh pr comment <n> -R <owner>/<repo> --body-file <f>`). In
  the app, a subagent's call of Kaimon's `ping` showed the app's dialog, as a call of the main
  agent does. No run of either agent under Antigravity has
  measured `gh pr review`, and no run has measured a subagent's prompt under `agy`.
- kind: not verified
- found: #78

### K103 · The Antigravity guard answers `ask`, not `deny`, to a command that writes `config.json` or an installed agent.

- location: `adapters/antigravity/adapter.py` `def guard_paths(`
- evidence: `guard_paths` puts `~/.gemini/config/config.json` and `~/.gemini/config/agents/**` in
  the `edit` list, which the guard applies to the tools that write or edit a file only, not to the
  words of a command (`hooks/guard/path_list.py` `return written(call, location)`). On a fixture
  home the guard answers `deny` to `write_to_file` and to `multi_replace_file_content`
  {`TargetFile`: `~/.gemini/config/config.json`} and `ask` to `run_command` {`CommandLine`:
  `cp /tmp/x ~/.gemini/config/config.json`} and to the same with
  `~/.gemini/config/agents/julia-critic.md`.
- kind: defect
- found: #80

### K104 · A rule that the install once wrote into the Antigravity grants stays after the settings template drops it.

- location: `adapters/antigravity/adapter.py` `def merge_grants(`
- evidence: `merge_grants` adds each rendered rule that a list lacks and removes no entry, because
  it cannot tell its own rules from the user's. A Kaimon tool or a command that the template moves
  from `allow` to `ask` or drops therefore stays in `config.json`'s `allow` list. The CLI's
  `settings.json` does not keep it: `merge_settings` sets its `permissions` to the rendered rules.
  Deny > Ask > Allow still applies a rule that moves to `deny` or `ask`.
- kind: defect
- found: #80

### K106 · `render_permissions` checks no entry of `sandbox.excludedCommands`, so a malformed one stops the install or renders a rule that allows every command.

- location: `adapters/antigravity/adapter.py` `rule = f"command({command.split()[0]})"`
- evidence: the loop takes `command.split()[0]` of each entry of
  `cfg.get("sandbox", {}).get("excludedCommands", [])` and checks nothing. An entry `""` raises
  `IndexError`, `excludedCommands: null` a `TypeError` and `sandbox: null` an `AttributeError`,
  each a traceback with exit 1. An entry `"*"` renders `command(*)`, and the app's documented rule
  syntax reads `*` as every command. The settings template holds none of them.
- kind: defect
- found: #84

### K107 · A terminal hangup or a SIGTERM to the pre-push hook does not reach its suite.

- location: `githooks/pre-push.jl` `function run_suite(`
- evidence: `run_suite` starts the suite with `Cmd(cmd; detach = true)`, in a session of its own,
  and passes an interrupt on to the suite's process group: the case "pre-push: an interrupted hook
  stops its suite" sends SIGINT to the hook and sees the suite end. A hangup of the terminal goes
  to the terminal's session, which does not hold the suite, and a SIGTERM ends the hook's `julia`,
  which has no handler for it. In both cases the suite and the test process of `Pkg.test` go on as
  orphans. A handler that passes these signals on as well trades one orphan case for another.
- kind: defect
- found: 2026-10-26, the critic of the hook programs

### K109 · A SIGKILL of `harness test` leaves its running parts as orphans, and frees its slot while they run.

- location: `lib/harness/testrun.py` `start_new_session=True`
- evidence: `run_part` starts each part with `start_new_session=True`, and the run stops the
  parts' process groups only from Python: on an error, an interrupt, a SIGTERM or a SIGHUP. A
  SIGKILL ends the run with no handler, so each running part goes on, and the 300 s limit, which
  the run keeps, no longer applies to it. The kernel frees the run's slot at once, so a third run
  can start beside the orphans.
- kind: defect
- found: 2026-10-26, the critic of the test runner

### K111 · No case of the `protection` part runs `gh()`.

- location: `lib/harness/protection.py` `def gh(`
- evidence: with `check=False` changed to `check=True` in the `subprocess.run` of `gh()`,
  `bin/harness test protection` still prints `part protection: 7 cases, 0 wrong`. So no case
  shows that a failed `gh` call reaches the retry and the `GhError`, and not a
  `CalledProcessError`.
- kind: missing test
- found: 2026-10-27, the critic of the strict-Python part

### K112 · Six branches of the pre-push hook have no case that fails when they change.

- location: `.githooks/pre-push` `exclude.append(remote_sha)`
- evidence: each of these mutants, applied alone with `harness mutate` and the parts `profile`
  and `environment`, survives, and the differential of the hook's 24 pushes (nine early pushes and
  the 15 runs of the profile part's cases) gives `0 differ` for each: the remote SHA of a branch
  never excluded (`.githooks/pre-push` `exclude.append(remote_sha)`), the range of a push to
  `main` always the SHA alone (`.githooks/pre-push`
  `commit_range = f"{old}..{sha}" if old.strip("0")`), the messages of an empty commit list sent
  to `git log` (`.githooks/pre-push` `if commits.stat().st_size > 0:`), a leak found on a push to
  `main` not refusing it (the `if leaks.leaks:` of `.githooks/pre-push` `def check_main_leaks(`),
  the `BAD` lines of a failed suite not printed (`.githooks/pre-push`
  `if body.startswith(b"BAD"):`), and a change of `Project.toml` selecting no Julia test
  (`.githooks/pre-push` `elif path == "Project.toml":`). The cases of the hook are
  `prepush_case` and `prepush_branch_cases` of `lib/harness/profile.py`, which run no push to
  `main` with a leak, with an earlier `main` or with a failing suite, and no branch push whose
  remote SHA is on no branch of `origin`; the bash hook had the same cases.
- kind: missing test
- found: 2026-10-29

### K113 · The shell-write check passes a target whose text starts with a scratch root and then climbs out of it with `..`.

- location: `hooks/guard/no_shell_file_write.py` `if not target or target.startswith(SCRATCH_PREFIXES):`
- evidence: `tree_write` returns False when the raw target starts with a scratch prefix, before it
  resolves `..`, so `echo x > /tmp/../<tree>/f.txt`, `echo x > $TMPDIR/../f.txt` and
  `echo x > ~/Research/.scratch/../Harness/f.jl` pass.
- kind: defect
- found: 2026-10-29, the critics of the guard core

### K115 · The shell-write check reads a command substitution inside a heredoc body as data.

- location: `hooks/guard/no_shell_file_write.py` `def cut_heredocs(`
- evidence: `cut_heredocs` removes each body before the command is read, and the shell runs a
  `$( … )` in an unquoted heredoc body, so `cat <<EOF` with the body line `$(echo x > f.txt)`
  passes.
- kind: defect
- found: 2026-10-29, the critics of the guard core

### K119 · The `gh api` check answers the first part that does not pass, so an `ask` before a `deny` is `ask`.

- location: `hooks/guard/gh_api_writes.py` `def verdict_of(`
- evidence: `verdict_of` returns at the first part that asks, so
  `gh api -X POST repos/example-org/X/issues && gh api -X DELETE repos/example-org/X` is `ask`, not
  `deny`.
- kind: defect
- found: 2026-10-29, the critics of the guard core

### K151 · The `gh api` check reads a cluster of short flags such as `-if` or `-iq` as no option, so it can read another endpoint than `gh` sends to.

- location: `hooks/guard/gh_api_writes.py` `def option(`
- evidence: `gh` reads `-if V` as `-i` and `-f V`, and `-iq V` as `-i` and `-q V`; `option` takes
  neither cluster as an option and reads `V` as the endpoint. So
  `gh api -if repos/own-org/r/issues/3=x/comments repos/other-org/r/issues/3/comments -f body=x`
  and the same command with `-iq` pass, while the command without the cluster asks.
- kind: defect
- found: 2026-11-09, the critics of the own-organisation rule of the `gh api` check

### K121 · What Claude Code does with a `PreToolUse` hook that passes its `timeout` is not measured here.

- location: `settings/settings.proposal.json` `"command": "{home}/.claude/hooks/guard --from claude || exit 2",`
- evidence: the template gives each guard hook `"timeout": 5`. If Claude Code reads a timeout as
  a non-blocking error, a guard that runs longer lets the call run. The probe gives the seconds of
  the guard's commands of 1 MiB and holds them to no limit of the hook, and no probe of Claude Code
  itself shows the effect.
- kind: not verified
- found: 2026-10-29, the critics of the guard core

### K124 · The oh-my-pi path guard reads no `cd` after `if`, and no `cd` whose directory a substitution makes empty, as a `cd` home.

- location: `hooks/guard/path_list.py` `def cd_words(`
- evidence: `cd_words` takes a `cd` as the first word of a part or after a word of `LEAD`, which
  holds no `if`, and reads `$(true)` as a directory. On a fixture home, with `~/.netrc` denied and
  the session in `~/Research`, the guard (`--from omp`) answers `deny` to ``cd `true`; cat .netrc``
  and passes ``if cd `true`; then cat .netrc; fi`` and `cd $(true); cat .netrc`, which read
  `~/.netrc`. The base's extension passes both too.
- kind: defect
- found: 2026-10-31, the critics of the OpenCode and oh-my-pi guard core

### K125 · The OpenCode path guard reads no `cd`, so a relative path after a `cd` home passes.

- location: `hooks/guard/frontends/opencode.py` `def shell_calls(`
- evidence: `shell_calls` gives the call the `workdir` or the session's directory as its working
  directory, and the path list resolves a relative word against it, not against the directory
  that a `cd` in the command sets. On a fixture home, with `~/.netrc` denied and the session in `~/Research`, the guard
  (`--from opencode`) answers `deny` to `cat ~/.netrc` and passes `cd; cat .netrc` and
  ``cd `true`; cat .netrc``, which read `~/.netrc`. The base's plugin passes both too.
- kind: defect
- found: 2026-10-31, the critics of the OpenCode and oh-my-pi guard core

### K127 · The SessionStart handler of the Antigravity layer reads the drift hook's output with `json`, not `jsonio`.

- location: `adapters/antigravity/adapter.py` `m = json.loads(t)["systemMessage"] if t else None`
- evidence: `TRANSLATE`, the handler that `hooks.json` runs as `python -c`, reads the output of
  `install-drift.py` with `json.loads(t)`, which keeps the last value of a key that an object
  holds twice and reads `NaN`. A `python -c` text has no `guard` package on its path, so it
  cannot import `guard.jsonio`, and ruff's ban of `json.loads` reads no code inside a string. The
  drift hook writes its output with `json.dumps`, so no such output of it is known.
- kind: defect
- found: 2026-10-31

### K128 · The stages of the Julia packages' pre-commit hook read the working tree, not the staged content.

- location: `githooks/pre-commit.jl` `function formatting(files)`
- evidence: `formatting`, `lint`, `nfc`, `ast_grep`, `test_layout` and `load` read the files on
  disk. The hook refuses a commit in which a staged `.jl` file also has changes that are not
  staged, that is, one that `git diff --name-only` lists, before any stage runs (`unstaged`), so
  each stage reads the staged text of every staged `.jl` file. The refusal costs the user a
  workflow: a `.jl` file cannot be committed in part, with `git add -p` or `git commit -p`, while
  the rest of its edits stay on disk. It leaves three cases open. `load` loads the whole package
  from disk, and `test_layout` reads every file below `test/`, the `.jl` files of `src/` and the
  pages of `docs/src/` on disk, so an unstaged edit of a file that the commit does not stage, or
  a file that is not tracked, still changes their verdict. A staged file of another type below
  `test/` is checked by `test_layout` as it is on disk. A
  `.jl` file that becomes a symlink to a file that is not tracked passes the formatting and load
  stages on that file, and a fresh checkout has the symlink without its target, so the package
  can fail to load there. The full fix, which may deserve doing later, checks a copy of the
  index, for example from `git checkout-index` into a temporary directory, in every stage; it
  removes the refusal and closes the three cases. The shell hook that `pre-commit.jl` replaced
  read the working tree the same way.
- kind: defect
- found: 2026-10-31, a review of the hook rollout's pull requests

### K130 · The formatting stage of the Julia packages' pre-commit hook has no time limit.

- location: `githooks/pre-commit.jl` `function formatted(`
- evidence: `formatted` calls JuliaFormatter's `format` in the hook's own process, one staged
  file at a time, with no limit. The lint stage and the load test run in `run_boxed`, with a
  limit of 60 s and 600 s; a staged file on which `format` does not end holds the commit until
  the user stops it. A whole-tree JuliaFormatter run has died inside SciML's `nest!` after 62
  minutes of CPU, as the header of `pre-commit.jl` records. The shell hook that `pre-commit.jl`
  replaced had no limit either. A fix runs the formatter in a child process under `run_boxed`,
  which loads JuliaFormatter once more per commit.
- kind: defect
- found: 2026-11-01, a review of the hook rollout's pull requests

### K131 · The time box of the Julia packages' pre-commit hook does not cap the output that it captures.

- location: `githooks/pre-commit.jl` `reader = @async read(out, String)`
- evidence: `run_boxed` reads the whole output of the lint stage and of the load test into one
  string, `read(out, String)`, and the stdout and the stderr of the ast-grep stage into two, and
  its limit is one of time only: 60 s for `fatou lint` and `ast-grep`, and 600 s for the load. A
  program that prints without end within the limit fills the hook's memory before the limit stops
  it. A fix reads the stream in blocks and keeps the first part only, for example the first
  megabyte, which the stages print from anyway: the lint stage prints its lines, and the load test
  at most 20 of them. The ast-grep stage reads each line of its stdout as one JSON object and
  skips itself on a line that does not parse, so a cut inside a line skips the stage.
- kind: defect
- found: 2026-11-02, a review of the hook rollout's pull requests

### K132 · The time box of the Julia packages' pre-commit hook has no bound for a process in uninterruptible I/O.

- location: `githooks/pre-commit.jl` `wait(p)`
- evidence: `run_boxed` sends the group SIGTERM at the limit and SIGKILL 5 s later, and waits
  for the program with `wait(p)`, which has no limit of its own. A process in uninterruptible
  I/O, such as a read from a network file system that does not answer, does not end on SIGKILL
  until the I/O returns, so the commit waits as long as the I/O does. The bound of 6 s after the
  SIGTERM covers the wait for the rest of the group, which comes after `wait(p)`, and not the
  wait for the program itself.
- kind: defect
- found: 2026-11-02, a review of the hook rollout's pull requests

### K133 · The pre-push hook of the Julia packages tests the working tree, not the commit that it pushes.

- location: `githooks/pre-push.jl` `function suite(pkg)`
- evidence: `suite` runs the tests in the repository's working tree, and `main` reads from the
  ref lines only whether a line pushes to `main` or `master`. The local SHA of the line is not
  checked out. So `git push origin topic:main` from a checkout of another branch tests that
  branch, and a change that is not committed takes part in the suite. A fix checks the pushed
  SHA out into a temporary worktree and runs the suite there, which costs a precompilation of
  the package in that tree.
- kind: defect
- found: 2026-11-02, a review of the hook rollout's pull requests

### K134 · The pre-push hook of a Julia project that is not a package ignores `test/Project.toml`.

- location: `githooks/pre-push.jl` `isfile(joinpath("test", "runtests.jl")) && return`
- evidence: for a `Project.toml` without a `name` or a `uuid`, `suite` runs
  `julia --project=. test/runtests.jl` in the root environment. `Pkg.test`, which a package
  gets, runs the tests in the environment of `test/Project.toml`; the fallback does not, so a test
  dependency that only `test/Project.toml` lists loads from the user's default environment where
  it is installed there, and fails to load otherwise. A project with a `name` and no `uuid` gets
  the fallback too, as the case "pre-push: a Project.toml with a name and no uuid runs
  test/runtests.jl" shows, although its `name` reads as a package.
- kind: defect
- found: 2026-11-02, a review of the hook rollout's pull requests

### K135 · The Julia packages' pre-commit and pre-push hooks can signal a freed group ID.

- location: `githooks/pre-commit.jl` `close(stop)`
- evidence: `run_boxed` closes its `stop` timer after the program and the output reader end. A
  timer that fires before `close` still runs its callback: Julia's `_trywait`
  (`base/asyncevent.jl:164` on 1.13.3) returns `true` for a timer that is set, also when it is
  closed. So a program that ends within the last yield before `close(stop)` gets a normal
  return, and the callback then sends SIGTERM to its group ID, which the system can have given to
  another group, and starts a SIGKILL timer that nothing closes. A probe of 300 runs, each with
  the limit at the program's end time, found no late signal, so the race is not seen to happen.
  The SIGKILL timers have the same race: `close(killer[])` of `run_boxed`
  (`githooks/pre-commit.jl` `close(killer[])`) and `close(killer)` of `run_suite` in `pre-push`
  (`githooks/pre-push.jl` `close(killer)`) do not stop a callback that is already queued, so its
  SIGKILL can reach the group ID after the box or the wait has ended. The wait of `run_suite` also
  checks the group with `group_alive`, by default `kill(-group, 0)` (`githooks/pre-push.jl`
  `while process_running(p) || group_alive(group)`), and its `killer` sends SIGKILL to `-group`
  (`githooks/pre-push.jl` `killer = Timer(_ -> signal(Base.SIGKILL), grace)`), on the raw group
  ID after the suite's leader is reaped, when the system can have given the ID to another group.
  No probe has been run for these.
- kind: not verified
- found: 2026-11-02, a review of the hook rollout's pull requests

### K137 · `srt_settings` raises a bare `KeyError` for a frontend that the policy does not name.

- location: `lib/harness/sandbox.py` `mine = policy.frontends[frontend]`
- evidence: `policy.frontends[frontend]` has no guard, so `srt_settings("codex", …)` ends with
  `KeyError: 'codex'`, not with a `HarnessError`. Every caller passes a name of `FRONTENDS`, and
  `load_policy` requires a table for each of them, so no command reaches it.
- kind: defect
- found: 2026-11-08, the review of the srt settings' pull request

### K138 · The shell checks of the guard do not read a word that an expansion makes, a script on standard input, or a script nested more than three levels deep.

- location: `hooks/guard/shell.py` `def scripts(`
- evidence: the checks read quotes, ANSI-C and locale quotes, and the scripts of `sh -c`,
  `bash -c`, `zsh -c` (and the other shells of `SHELLS`) and `eval`, three levels deep, and run
  no other expansion. `guard --from claude` in a checkout of an own organisation answers `deny`
  to `bash -c 'git push --force-with-lease origin main'` and `pass` to each of these, which run
  the same push: `g=git; $g push --force-with-lease origin main`,
  `o=--force-with-lease; git push $o origin main` and
  `echo 'git push --force-with-lease origin main' | sh`. A subcommand that the shell expands, as
  in `git p$(printf u)sh`, is unknown to the git write and push-deletion checks, which then ask or
  refuse. The same holds for the other
  writes of the checks, such as `x=rm; $x -rf ~/Research/Papers`, and for a script four levels
  deep, such as `eval eval eval eval rm -rf ~/Research/Papers`. The check of a shell write and the
  check of a `git init` or `git clone` in a working tree read no script of `sh -c` or `eval`:
  `bash -c 'echo x > CHANGELOG.md'` and `bash -c 'git init probe'` pass in a working tree. The
  check of a shell write, and the misleading-error check where it reads a `$( … )` fragment, read
  an ANSI-C quote in bash's dialect only: `python3 $'\-'c "open('src/x.jl','w').write('x')"`
  passes, which zsh runs as `python3 -c`. fish's `-C` and `--init-command` scripts are not read.
  A lease push through `git -C $d` whose target is a default branch of that repository other than
  `main` and `master` asks rather than refuses: the check cannot read the directory. The sandbox
  stays the containment; for Antigravity, K88 is the same limit of its Bash rules.
- kind: defect
- found: 2026-11-08

### K139 · A long command with an ANSI-C quote can take the guard past the hook's time limit.

- location: `hooks/guard/shell.py` `def dialects(`
- evidence: `readings` and `joined` read a text that holds `$'` or `$"` in three dialects, so such
  a command costs about three readings where another costs one. A probe of the third pre-PR
  verification, one process per run under a load average of 40 to 44, measured a 1 MiB command
  of `eval rm …` units with one `$'x'` at 7.1 s, against 3.2 s for the same command read in one
  dialect, and the settings template gives the guard hook a `timeout` of 5 s. No case of
  `hooks/probe.py` times a 1 MiB command that holds `$'`, and no case of a 1 MiB command holds
  the guard to the hook's limit. Not measured on an idle machine.
- kind: not verified
- found: 2026-11-08

### K140 · The shell checks of the guard read no command whose bash reading has an open quote, also where dash's reading is closed.

- location: `hooks/guard/shell.py` `def readings(`
- evidence: `readings` returns None when a quote of bash's reading is open, and drops the `plain`
  reading, which can be closed. `rm_scope` asks on None, and `git_writes` and `git_push_delete`
  when the text can hold one of their writes (`unread_write`); the other checks pass.
  `guard --from claude` answers `pass` to `git add -A $'\'' $'`,
  `gh api -X DELETE repos/a/b $'\'' $'`, `git archive -o x.tar HEAD $'\'' $'`,
  `gh pr create … $'\'' $'` and
  `gh run watch --interval 5 $'\'' $'`, where origin/main (28b2706f) answers `deny`; it asks for
  the same suffix after `rm -rf ~/Research/Papers` and after a lease push to `main`. bash, zsh and
  macOS `/bin/sh` refuse each line and run nothing. dash reads `$'` as a `$` and a quote, and runs
  each write. Returning None only when no dialect reads the text changes the contract that the
  checks build on.
- kind: defect
- found: 2026-11-08, the fourth pre-PR verification of `guard/bypass-gaps`

### K141 · The bash dialect of the guard reads `\c` of an ANSI-C quote as bash 3.2 does in one case and as bash 5.3 does in another.

- location: `hooks/guard/shell.py` `def escape(`
- evidence: bash 5.3 reads `$'x\c\\y'` as `x`, the control character 0x1C and `y`; bash 3.2
  (`/bin/bash` and `/bin/sh` on macOS) and the guard keep a backslash after the 0x1C. bash 3.2
  reads `$'x\c'y` as `x\y`; bash 5.3 and the guard read it as `x\cy`. Each difference leaves a
  control character or a backslash in the word, so no word of ASCII letters comes of it.
- kind: defect
- found: 2026-11-08, the fourth pre-PR verification of `guard/bypass-gaps`

### K142 · `install_tree` fails after it has linked the new tree when a file or a link is in `<command>/`.

- location: `lib/harness/setup.py` `if other.name != release.version:`
- evidence: after `part.replace(link)`, the loop calls `shutil.rmtree` on each entry of
  `<command>/` but the new version. A file there, such as the `.DS_Store` that Finder writes, makes
  it raise `Not a directory`, and a link makes it raise too. The step
  then reports `cannot install the tree of …`, while `~/.local/bin` already links into the new
  version, and the old version stays. Read from the code, not probed. The srt step removes only
  the links and the directories (`remove_others`).
- kind: defect
- found: 2026-11-08, the review of the srt pin's pull request

### K143 · `harness setup` counts a pre-release as its release.

- location: `lib/harness/setup.py` `def installed_version(`
- evidence: `installed_version` returns the first match of `VERSION`, `\d+(?:\.\d+)+`, so
  `v22.12.0-rc.1` reads as `22.12.0`, and `meets` passes it for each minimum of a tool and for the
  Node.js 22.12.0 that the srt step asks for. K83 is the same reading in `harness doctor`, with its
  own code.
- kind: defect
- found: 2026-11-08, the review of the srt pin's pull request

### K144 · The site check does not check the sidebar link to `components/sandbox.md`.

- location: `docs/scripts/check-site.mjs` `const MENU = [`
- evidence: `MENU`, the list of "every page of docs/src/", names ten pages of
  `docs/src/components/` and not `components/sandbox.md`, which `docs/.vitepress/config.mts`
  `link: '/components/sandbox'` links in the sidebar. So `node scripts/check-site.mjs` does not
  check that each sidebar links the page, that its built page exists, that its built tables keep
  the rows of its source, or that each link of its text to a heading finds that heading.
- kind: missing test
- found: 2026-11-09, the review of the probe battery's pull request

### K145 · In a cmux terminal `agentbox agy` gives `srt` cmux's `agy` wrapper, not the real `agy`.

- location: `sandbox/agentbox` `resolve() {`
- evidence: a cmux terminal puts `/Applications/cmux.app/Contents/Resources/bin` early on the
  `PATH`, and that directory holds `agy`, a bash script whose header reads `# cmux agy wrapper -
  installs cmux hooks and captures launch metadata.` The filter of `resolve` skips only the
  entries that match `*/cmux-cli-shims/*` or `*/cmux-cli-shims`, so `command -v agy` there finds
  the wrapper. A critic's probe with that directory first on the `PATH` saw
  `srt-program='/Applications/cmux.app/Contents/Resources/bin/agy'`. Whether `agentbox` skips this
  directory too is a decision that the cmux-cli-shims filter does not make.
- kind: found late
- found: 2026-11-09, the review of the cmux and caches pull request of `agentbox`

### K146 · A frontend probe past its time limit expects `holds <word>`, also where it expects the word to be missing.

- location: `scripts/probe-agentbox.py` `expected or f"holds {ask.word}"`
- evidence: `ask_row` writes the expectation of a timeout as `expected or f"holds {ask.word}"`
  and does not read `ask.holds`. So an F3 that passes `--timeout` has the expectation
  `holds READABLE` in its row, where F3 expects `lacks READABLE`. The verdict `timeout` is right;
  only the `expected` cell is false. Read from the code, not probed.
- kind: defect
- found: 2026-11-09, the build of the probe battery's fixes

### K147 · A line of `## Listeners` can name a frontend for a port where that frontend got another status.

- location: `scripts/probe-agentbox.py` `def listener_lines(`
- evidence: `listener_lines` collects the ports and the frontends of one command, status and
  verdict as two separate sets, so a line names every port of the group under every frontend of
  the group. With `alpha` on 7001 and 56925, where `omp` gets 200 at 7001 and every other row is
  401, `report.md` holds ``- `alpha` answers `401`, `match`: 2 ports (7001, 56925), under claude,
  omp and agy``, and a second line ``- `alpha` answers `200`, `MISMATCH`: 1 port (7001), under
  omp``. `report.tsv` holds the exact rows.
- kind: defect
- found: 2026-11-09, the review of the probe battery's fixes

### K152 · The detail of a failed frontend probe misses an `error:` line at the start of stderr when stdout has no final newline.

- location: `scripts/probe-agentbox.py` `def error_head(`
- evidence: `error_head` splits the joined `out + err` into lines, so stderr's first line joins the
  last line of stdout. `error_head("a\nb\nabc" + "error: bun failed\n")` gives
  `'a b abcerror: bun failed'`, the whole text: the anchored `^\s*error:` of `ERROR_LINE` does not
  match `abcerror:`. With a final newline on stdout it gives `'error: bun failed'`. `says` splits
  each stream on its own; `error_head` does not.
- kind: defect
- found: 2026-11-10, the review of the probe battery's word rule and error head

### K148 · The same-file checks of the network lists and the deduplication of `merged` compare hosts as exact strings, while `denies` folds case.

- location: `lib/harness/network.py` `if both := [h for h in out[key] if h in out["deny"]]:`
- evidence: `read` refuses a host in `allow` and `deny` of one file, and a host in `fetch` and
  `allow`, only when both entries are the same string (`lib/harness/network.py`
  `if both := [h for h in out[key] if h in out["deny"]]:` and `lib/harness/network.py`
  `if both := [h for h in fetch if h in out[key]]:`), and `merged` drops an entry of the overlay
  only when the harness list holds the same string (`lib/harness/network.py`
  `list(dict.fromkeys(e for _, data in files for e in data.get(key, [])))`). `denies`
  matches without regard to case. So an overlay `allow = ["GitHub.com"]` gives the two rules
  `WebFetch(domain:github.com)` and `WebFetch(domain:GitHub.com)`, and `allow = ["f.org"]` with
  `fetch = ["F.org"]` in one file passes `read`; `generate` then refuses it as a `fetch` host that
  the `allowedDomains` entry `f.org` covers. No host is reached that no entry grants.
- kind: defect
- found: 2026-11-09, the review of the network lists' `fetch` key

### K153 · No `Read` permission deny and no OpenCode guard path covers `~/.config/anthropic/credentials` or `~/.gemini/jetski-standalone-oauth-token`.

- location: `settings/settings.proposal.json` `"Read(/{home}/.claude/.credentials.json)",`
- evidence: `~/.claude/.credentials.json` and the credential files of `omp` and `opencode` each
  have a `Read(/{home}/…)` deny in the template's `permissions.deny` (from
  `settings/settings.proposal.json` `"Read(/{home}/.claude/.credentials.json)",` on) and an entry
  in `settings/guard-paths.json`.
  The two paths are only in the template's `sandbox.filesystem.denyRead` and
  `sandbox.credentials.files`: `grep -n 'anthropic\|jetski'
  settings/settings.proposal.json settings/guard-paths.json` finds those four
  lines and nothing else. So no permission rule and no guard path refuses a frontend's own read
  tool, as distinct from its shell, on either path.
- kind: found late
- found: 2026-11-10, the review of the srt files for Claude Code's Anthropic login and `agy`'s
  token file

### K154 · With `GIT_GLOB_PATHSPECS=1`, `GIT_LITERAL_PATHSPECS=1` or `GIT_NOGLOB_PATHSPECS=1`, the Julia packages' pre-commit hook lists no staged `.jl` file below the repository's root.

- location: `githooks/pre-commit.jl` `jl = staged("--diff-filter=ACMRT", "--", "*.jl")`
- evidence: `main` takes the staged files from `staged("--diff-filter=ACMRT", "--", "*.jl")`.
  Under `GIT_GLOB_PATHSPECS=1`, git reads `*.jl` as a glob in which `*` matches no `/`: with
  `src/Fixture.jl` and `top.jl` staged, `git diff --cached --name-only --diff-filter=ACMRT --
  '*.jl'` prints both by default and only `top.jl` with the variable. Under
  `GIT_LITERAL_PATHSPECS=1`, git reads `*.jl` as a literal path: with `src/Fixture.jl` staged,
  the listing is empty. So no stage checks a file below `src/`, and a commit that adds an `@show`
  to `src/Fixture.jl` passes with exit 0 and no `ast-grep` line, under either variable. Under
  `GIT_NOGLOB_PATHSPECS=1`, git reads `*.jl` as a literal path too: with `src/Fixture.jl` and
  `top.jl` staged, the listing is empty. The launcher lists the files with the same pathspec,
  at `githooks/pre-commit` `--diff-filter=ACDMRT -- '*.jl'`. A fix runs both listings without
  `GIT_GLOB_PATHSPECS`, `GIT_LITERAL_PATHSPECS` and `GIT_NOGLOB_PATHSPECS`, as `added_lines` runs
  its diff without the variables that change its hunks.
- kind: defect
- found: 2026-11-11, the arbitrator's diagnosis of the second critic round of the pre-commit
  ast-grep stage

### K155 · The docstring of `git_writes.py` and *Guard hooks* say that the settings template holds no rule for the lease push, but the template allows one form and denies three.

- location: `hooks/guard/git_writes.py` `does not lift a matching`
- evidence: the docstring (`hooks/guard/git_writes.py` `does not lift a matching`) says "a hook's
  `allow` does not lift a matching `ask` or `deny` rule, so the template holds no rule for these
  forms and the check answers both ways"; `docs/src/safeguards/guard-hooks.md` `does not lift a`
  says the same of the settings. The template's `permissions.allow` holds
  `Bash(git push --force-with-lease=* origin HEAD:refs/heads/*)` (`settings/settings.proposal.json`
  `"Bash(git push --force-with-lease=* origin HEAD:refs/heads/*)",`), and its `deny` holds
  `Bash(git push --force-with-lease)` and the same lease form for `main*` and `master*`. The
  denies agree with the check, which refuses a lease push to a default branch or to no branch. The
  allow rule matches the `HEAD:refs/heads/<branch>` form whatever `origin` is, where the check
  asks for an `origin` outside the own organisations. Whether Claude Code then asks, because the
  hook asks, or runs the push, because the rule allows it, is not measured here. Either the
  docstring and the page name the four rules, or the template drops the allow rule.
- kind: docs
- found: 2026-11-11, PR #241 (the docs restructure)

### K156 · `julia-branch-verifier` names a "seven-point pass" but defines six points, numbered 1 and 3–7.

- location: `agents/julia-branch-verifier.md` `Runs the seven-point pass`
- evidence: the description (`agents/julia-branch-verifier.md` `Runs the seven-point pass`) says
  "Runs the seven-point pass", and the output shape (`agents/julia-branch-verifier.md`
  `Scope: full seven points`) says "Scope: full seven points". The table of points
  (`agents/julia-branch-verifier.md` `| **1 · correctness, quality, concision** |` and the five
  rows after it) has the rows **1 · correctness, quality, concision**, **3 · type piracy and
  ambiguities**, **4 · type instability**, **5 · avoidable allocations**, **6 · stale comments,
  present tense** and **7 · history only in `CHANGELOG.md`**; no point 2 is defined anywhere in
  the file.
  `docs/src/components/agents.md` `seven-point pass on the diff only, for example` repeats
  "seven-point pass". A fix says six, or renumbers the points 1–6; a renumbering also changes
  "points 1,3,6,7 only" of the output shape (`agents/julia-branch-verifier.md`
  `points 1,3,6,7 only`) and every "point 3" and "point 4" of the file.
- kind: docs
- found: 2026-11-11, PR #241 (the docs restructure)

### K157 · A `--bind-try` or `--ro-bind-try` destination counts as an effective mount point of a job even when its source is missing on the host.

- location: `lib/harness/jobsandbox.py` `bound = effective([*reads, *writes, *denies, *back])`
- evidence: `job_pins` skips each path that `effective([*reads, *writes, *denies, *back])` holds,
  and the read paths, write paths and files written back are bound with `--bind-try` or
  `--ro-bind-try`. Where the source of such a bind is missing, `bwrap` makes no mount, so the path
  is no mount point in the job's namespace, and the other job can put a link there between this
  job's `jobbox` check and its mount. On the shipped list each such path is a write deny or a pin
  of one of the jobs, which `harness setup` creates (`linux_dirs`, `linux_files`): a probe of
  `sandbox/daemon.toml` with the home `/h/a.b` finds
  `~/.julia/bin`, `~/.julia/juliaup`, `~/.julia/environments/apps` and juliaup's lock file. A
  list that E5f extends can add a `-try` destination that setup does not create. A fix counts a
  `-try` destination only where setup creates it.
- kind: defect
- found: 2026-11-11, the verify-4 critic of part D2

### K158 · `check_entry` takes `deny` and `infrastructure` entries that srt 0.0.81 refuses, so one such entry makes every frontend's srt settings file invalid.

- location: `lib/harness/network.py` `def check_entry(`
- evidence: `check_entry` takes a port with a leading zero and a host of one label: `check_entry`
  passes `deny` entries `x.org:08080` and `intranet` and `infrastructure` entries `intranet` and
  `*.org`. srt's schema (`sandbox-config.js`, `domainPortPatternSchema` for `allowedDomains`,
  `deniedDomainPatternSchema` for `deniedDomains`) takes a port only as `[1-9][0-9]{0,4}` and a
  name only with a dot, other than `localhost`, and a `*.X` only where `X` has two labels or more
  (`domain-pattern.js`). The entries reach `allowedDomains` and `deniedDomains` of every
  frontend's file through the template, so srt's schema refuses the file; no session has run
  srt on such a file. No list of the harness holds such an entry; an overlay can. The frontend
  entries of `frontend_entries` have the closed grammar.
- kind: defect
- found: 2026-11-12, the planning of part E5k

### K162 · `spec-gate.py` reads the whole section for a `sections` cell such as `§J (J9)`, not the entry of that part.

- location: `scripts/spec-gate.py` `keys = [k.split()[0] for k in keys`
- evidence: `scripts/spec-gate.py` `for k in cell.split(",")]` splits the cell at the commas, and
  `scripts/spec-gate.py` `keys = [k.split()[0] for k in keys` keeps only the first word of each
  key, so `§J (J9)` becomes `J` and the parenthesised entry name is dropped.
  `scripts/spec-gate.py` `body = "\n".join([text[k] for k in found]` then takes the whole text of
  the `§J` heading, which `sections()` (`scripts/spec-gate.py` `def sections(lines):`) maps up to
  the next heading of the same or a higher level, as the part's body. The label check
  (`scripts/spec-gate.py` `missing = [lab for lab in LABELS if lab not in body]`) and the
  **Files** check (`scripts/spec-gate.py` `across = spans(body, home(repository))`) therefore
  read every part's entry in the section. A fixture with the
  cells `§J (J1)` and `§J (J2)`, one `## §J` section, and the directories `Packages/Example` and
  `Harness` under `RESEARCH_ROOT`: with only J1's entry holding **Decided at the edges** and
  **Tests catch**, the gate prints `J2	PASS` and exits 0 (a false PASS); with only J2's **Files**
  naming `Harness/scripts/x.py`, it prints `J1	SPANS Harness, Packages/Example` and exits 1 (a
  false FAIL). On a task file whose parts share one section, a `Harness` part gets a false
  `SPANS` from another part's **Files**. The fix waits for the next change to the plan tooling.
- kind: defect
- found: 2026-11-13, a false `SPANS` of the spec gate on a part whose entry shares a section

### K164 · On macOS, `write_zshrc` creates an empty `~/.zshrc` in a home that holds none, against the header's "writes nothing".

- location: `sandbox/probe-daemon.jl` `function write_zshrc(`
- evidence: with `linux` false, the probe opens `home/.zshrc` to append whether or not it exists.
  On a fresh `mktempdir()` home, `ProbeDaemon.write_zshrc(h; linux = false)` gives `allowed`, and
  `h/.zshrc` then exists with 0 bytes. Under a profile that allows the append, a session's run on
  a Mac without `~/.zshrc` leaves that file behind; the header comment says the probe "opens the
  file to append and writes nothing". The decision for the probe names Linux only, so the macOS
  branch is unchanged.
- kind: defect
- found: 2026-11-15, the spec of part D4 of the sandbox plan

### K165 · The launcher check reads Claude Code's sandbox setting from one user-level `settings.json` and from no file that Claude Code may merge above it.

- location: `hooks/guard/launcher.py` `def sandbox_on(`
- evidence: `sandbox_on` reads one file: for the Code tab `~/.claude/settings.json`, and for a
  session that `claudex` starts `settings.json` in its `CLAUDE_CONFIG_DIR`. `grep -n 'settings'
  hooks/guard/launcher.py` shows no other settings file. Claude Code also merges managed settings,
  `--settings`, and a project's `.claude/settings.json` and `.claude/settings.local.json` above the
  user file. Where one of them sets `"sandbox": {"enabled": false}`, the sandbox may be off while
  the guard passes. That precedence is a critic's reading of Claude Code's settings and is not
  checked here: no check may run a frontend.
- kind: not verified
- found: 2026-11-16, the critic of part G4a of the sandbox plan

### K166 · `ci-triage` gives one count of required status checks for every repository, but a repository with test groups requires more.

- location: `agents/ci-triage.md` `There are **five`
- evidence: the agent says "There are **five required status checks**". `required_checks` of
  `lib/harness/protection.py` returns the four Julia checks once per group of
  `test/ci-groups.toml` that their entry runs on a pull request, or once with no group where the
  file sets `split = false`, the doctests and the jobs of its `workflows`: nine for the groups
  `core` and `long` (`GROUPED_CHECKS` of the `protection` cases). The count of the base, seven, had
  the same limit.
- kind: docs
- found: 2026-11-16, the critic round of the tiered CI matrix

### K167 · BlueStyle turns the platform `GROUPS` line of both forms of `runtests.jl` into an `if` block, and `test-layout.jl` then reports D5.

- location: `scripts/test-layout.jl` `platform = :(const GROUPS = isempty($sel) ?`
- evidence: the checker compares `GROUPS` with the expression
  `isempty(sel) ? (Sys.isapple() && Sys.ARCH === :aarch64 ? [..., "metal"] : [...]) : sel`.
  JuliaFormatter with `style = "blue"` rewrites the inner ternary into an `if` block, so a
  repository with a `metal` group gets `[D5] GROUPS is not the platform form`. SciML, the house
  style, Default and YAS keep the ternary and pass. The serial form's platform line has the same
  shape.
- kind: found late
- found: #328

### K168 · Three comments of `test-layout.jl` say "the groups that an empty `ARGS` runs", which is incomplete for the parallel form.

- location: `scripts/test-layout.jl` `# the groups that an empty ARGS runs`
- evidence: the comment `scripts/test-layout.jl` `# the groups that an empty ARGS runs`, the
  docstring of `ci_groups` (`scripts/test-layout.jl` `function ci_groups(`) and the docstring of
  `default_groups` (`scripts/test-layout.jl` `default_groups(repo) = something(`) say "an empty
  `ARGS`". In the parallel form an `ARGS` of only `--` arguments, such as `["--jobs=3"]`, gives an
  empty `SELECTED` and runs the same default groups. The rest of the file says "an empty selection".
- kind: docs
- found: #328

### K169 · On a case-insensitive file system, the launcher check refuses a `CLAUDE_CONFIG_DIR` that names `~/.config/claudex` with another case.

- location: `hooks/guard/launcher.py` `if config != Path(home, ".config", "claudex").resolve():`
- evidence: `CLAUDE_CONFIG_DIR` set to `<home>/.config/CLAUDEX`, the same directory on APFS, gives
  `deny`: `Path.resolve()` keeps the case of the spelling, so the comparison with
  `<home>/.config/claudex` fails. The check fails closed; only such a spelling is refused.
- kind: found late
- found: 2026-11-16, the critic of part G4a of the sandbox plan

### K170 · `harness doctor` does not count `~/.config/claudex/settings.json` as a file of an unchosen Claude Code layer.

- location: `lib/harness/doctor.py` `destinations = [root / "settings.json", root / install.STAMP]`
- evidence: `unchosen` lists the destinations of the Claude Code layer by hand, as
  `root / "settings.json"`, `root / install.STAMP` and the files of `copies`, with `root` the
  home's `.claude`. The adapter's `plan` also writes `~/.config/claudex/settings.json`, which that
  list does not hold, so a home in which only that file of the layer exists gives no WARN.
- kind: defect
- found: 2026-11-15, the spec of part G4b of the sandbox plan

### K171 · `ci_groups`, `ci_workflows`, `ci_once` and `ci_options` of `test-layout.jl` infer `Any` for a list that is a `Vector{String}` at run time.

- location: `scripts/test-layout.jl` `gs = Vector{String}(gs)`
- evidence: `Vector{String}(x)` on a value read from the parsed TOML, which is `Any`, does not
  narrow for inference (`scripts/test-layout.jl` `gs = Vector{String}(gs)`,
  `scripts/test-layout.jl` `return (Vector{String}(ws), problems)` and `scripts/test-layout.jl`
  `return (Vector{String}(once), problems)`). `Base.return_types` gives
  `Tuple{Any, Vector{String}}` for `ci_groups`, `ci_workflows` and `ci_once`, and
  `Tuple{Bool, Any}` for `ci_options`. At run time the lists are `Vector{String}`: `ci_options` on
  a file with `once = []` returns a `Tuple{Bool, Vector{String}}`. A `::Vector{String}` assertion
  on each conversion fixes the inferred types.
- kind: defect
- found: 2026-11-17, the branch verifier of part E2a of the test-speed plan

### K172 · The worktree hook prints a traceback for a `WorktreeRemove` whose `worktree_path` holds a NUL byte.

- location: `hooks/worktree.py` `path = Path(where).resolve()`
- evidence: `remove` calls `Path(where).resolve()` on the payload's `worktree_path`, which raises
  `ValueError: lstat: embedded null character in path`, and `handle` does not catch it:
  `printf '%s' '{"hook_event_name":"WorktreeRemove","worktree_path":"/a\u0000b"}' | python3.14
  hooks/worktree.py` ends in that traceback, with exit 1. The payload gives the same traceback on
  `f3a56a15`. Through the worktree broker, the traceback comes back as the reply's `stderr`.
- kind: defect
- found: 2026-11-17, the fix round of part G3a of the sandbox plan

### K175 · The worktree hook's `git fetch` reads a legacy `.git/remotes/<name>` or `.git/branches/<name>` file, whose URL the config check does not see.

- location: `hooks/worktree.py` `proc = run_git("fetch", "--quiet", "origin"`
- evidence: `checked_config` reads only `.git/config`, and `remote_url` tests only the URLs there.
  A repository whose config has no `remote.origin` and whose `.git/remotes/origin` holds
  `URL: ext::sh -c touch% <marker>` passes the check, and git 2.54.0 reads that file for the
  hook's fetch: it warns `reading remote from "remotes/origin", which is nominated for removal`.
  `GIT_ALLOW_PROTOCOL=https:ssh` of `run_git` stops this URL: the fetch exits 128 with `fatal:
  transport 'ext' not allowed`, and the marker is not written. With `GIT_ALLOW_PROTOCOL=ext`, the
  same `git fetch origin` writes the marker. A `.git/branches/origin` that holds the line
  `ext::sh -c touch% <marker>` gives the same three results, with the warning `reading remote
  from "branches/origin"`. An `https://` or `ssh://` URL in either file reaches the fetch with no
  test of its form.
- kind: defect
- found: 2026-11-18, the verification of part G3a of the sandbox plan

### K176 · The worktree hook's git reads the user's global and system config, so a global `filter.lfs` driver runs outside the sandbox on a branch that a sandboxed program made.

- location: `hooks/worktree.py` `def run_git(`
- evidence: `run_git` sets `GIT_DIR`, `GIT_ALLOW_PROTOCOL` and the two `-c` options, and passes the
  caller's `HOME`, so git reads `~/.gitconfig`, `~/.config/git/config` and the system config.
  `checked_config` refuses every `filter.*` key of the repository's `.git/config`, but not of
  those files. `git worktree add` checks out the branch, and a `.gitattributes` with
  `filter=lfs` on a branch that a program inside the sandbox committed makes git run the
  global `filter.lfs.smudge` command, `git-lfs`, on content that the program chose. On the direct
  path, without `--boxed`, as in the Code tab, `claudex` or a plain session, that git runs outside
  the sandbox; a child of the worktree broker under `agentbox` runs it with `--boxed`, inside srt.
  No case shows what `git-lfs` then does.
- kind: not verified
- found: 2026-11-17, the verification of part G3a of the sandbox plan

### K178 · The worktree hook's git inherits every `GIT_*` variable of its caller except `GIT_WORK_TREE` and `GIT_COMMON_DIR`.

- location: `hooks/worktree.py` `if key not in UNSET}`
- evidence: `run_git` drops only the names of `UNSET`, `GIT_WORK_TREE` and `GIT_COMMON_DIR`, and
  sets `GIT_DIR` and `GIT_ALLOW_PROTOCOL`. `GIT_INDEX_FILE`, `GIT_OBJECT_DIRECTORY`,
  `GIT_CONFIG_COUNT` with its `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>`, and
  `GIT_CONFIG_PARAMETERS` reach every git that the hook starts, and the config check does not
  read the config that the last three give. The process that starts git is a child of the broker,
  which `agentbox` starts before srt, or, without `AGENTBOX`, the hook that the frontend starts, so
  a program in srt sets none of them.
- kind: found late
- found: 2026-11-18, the verification of part G3a of the sandbox plan

### K179 · No case of the worktree hook's tests sets a `GIT_DIR` in the caller's environment, so a change that lets the caller's value override the pin passes.

- location: `hooks/worktree.py` `env["GIT_DIR"] = str(repo / ".git")`
- evidence: `run_git` builds `env={**env, "GIT_DIR": …, …}`, so its own `GIT_DIR` wins today. A
  mutant `env={"GIT_DIR": …, **env, …}` survives `probe.py payloads`, because the case of the
  caller's `GIT_COMMON_DIR` and `GIT_WORK_TREE` sets no `GIT_DIR`. A `GIT_DIR` in that case's
  caller environment makes its assertion that every git holds the pinned `GIT_DIR` kill the mutant.
- kind: missing test
- found: 2026-11-18, the verification of part G3a of the sandbox plan

### K180 · The pre-commit hook counts the end line of an ast-grep hit as covered even when the hit ends at column 0 of that line.

- location: `githooks/pre-commit.jl` `last = range["end"]["line"]::Int + 1`
- evidence: `hit` sets `last = range["end"]["line"]::Int + 1`. ast-grep 0.51.3 reports the end
  column as exclusive: `printf 'x = 1\ny = 2\n' | ast-grep run -p 'x = 1' -l python
  --json=stream --stdin` gives `"end":{"line":0,"column":5}` for the 5-character match. So a hit
  that ends at column 0 does not cover its end line, yet `ast_grep` intersects `h.first:h.last`
  with the added lines, and a commit that adds only that line is blocked by a hit that it does not
  touch. The fix that CodeRabbit proposes is
  `last = range["end"]["line"]::Int + (range["end"]["column"]::Int > 0)`. Not reproduced: it needs
  an error rule whose match ends after a newline.
- kind: not verified
- found: 2026-11-21, CodeRabbit on a pull request of the learning package

### K181 · A staged `.jl` file that is edited on disk while the pre-commit stages run is judged on the new content.

- location: `githooks/pre-commit.jl` `partly = unstaged(jl)`
- evidence: `main` refuses a staged `.jl` file with unstaged changes once, before any stage runs.
  The stages then read the files on disk. An editor save during `lint` or `ast_grep` makes the
  disk differ from the index, so the hook can pass on content that the commit does not hold, or
  fail on content that it does not hold. A second `unstaged(jl)` check after the last stage, or
  stages that read an index snapshot, would close it. Not reproduced: it needs a save during a
  commit.
- kind: not verified
- found: 2026-11-21, CodeRabbit on a pull request of the learning package

### K182 · The `ci-groups` rule of `test-layout.jl` accepts a group name of `test/ci-groups.toml` that ends in a newline.

- location: `scripts/test-layout.jl` `const CI_GROUP_NAME =`
- evidence: `CI_GROUP_NAME = r"^[a-z][a-z0-9]*$"`, and PCRE's `$` also matches before a final
  newline: `julia --startup-file=no -e 'println(occursin(r"^[a-z][a-z0-9]*$", "training\n"))'`
  prints `true`; with `\z` in place of `$` it prints `false`, and `"training"` still matches. A
  TOML string `"training\n"` therefore passes the rule at `scripts/test-layout.jl`
  `occursin(CI_GROUP_NAME, g)`, and the `groups` jobs of the
  workflows refuse it with `re.fullmatch`, so the failure shows in CI and not in the hook.
- kind: defect
- found: 2026-11-21, CodeRabbit on a pull request of the learning package

### K183 · `tests_lines` of `test-layout.jl` takes the first child of a pair as its label, which is the operator for a pair in prefix form.

- location: `scripts/test-layout.jl` `function tests_lines(`
- evidence: `tests_lines` returns `JS.source_line(first(kids(f)))` for each pair `f` of `TESTS`.
  `tests_table` accepts `(=>)(label, path)` as well as `label => path`. For the prefix form, the
  first child is the operator, so a call that starts on the line before its label makes the rule
  D10 read the wrong line. `tests_lines` of a file that holds
  `const TESTS = ["broken" => ["a" => "a.jl", (=>)(` and, on the next line, `"b", "b.jl")]]`
  returns `[1, 1]`; the label `"b"` is on line 2. No repository writes a pair in prefix form.
- kind: defect
- found: 2026-11-21, CodeRabbit on a pull request of the learning package

### K189 · The `--help` description of `harness worktree` says that the frontend has no worktree hook, and then runs the installed worktree hook.

- location: `lib/harness/worktree.py` `description="Run the installed worktree hook`
- evidence: `register` describes the subcommand as "Run the installed worktree hook,
  ~/.claude/hooks/worktree.py, with the payload of a WorktreeCreate or WorktreeRemove event, for
  a frontend that has no worktree hook." The OpenCode and oh-my-pi deltas say "This frontend has
  no `WorktreeCreate` event" for the same fact. Commit `8b78c846` has the same text.
- kind: docs
- found: 2026-11-22, a builder of the branch `sandbox/part-g3e`

### K190 · The worktree broker stops a boxed child that runs longer than `WORK`, or that runs when the broker gets SIGTERM or SIGHUP, with a `SIGKILL` to the child alone, so the child's running `git` goes on.

- location: `hooks/worktree.py` `def respond(`
- evidence: `respond` runs `worktree.py --boxed <profile>` with `subprocess.run(…, timeout=WORK)`.
  On the timeout, `subprocess.run` sends `SIGKILL` to that child's process ID and to nothing else.
  The child starts each `git`, or the `srt` of it, in a session of its own (`run_git`), and its
  handlers for SIGTERM and SIGHUP that stop that session's group cannot run on a `SIGKILL`. So a
  `git` that the child started when `WORK`, 400 s, ran out keeps running until it ends by itself.
  A SIGTERM or SIGHUP to the broker during a request takes the same path: the broker's handler
  `ended` raises SystemExit inside `subprocess.run`, whose bare `except` also sends `SIGKILL` to
  the child alone. The child stops its `git` only where the same signal reaches it too, as a
  signal to the broker's process group does, and its stop ends before that `SIGKILL`. Read from
  the code of `respond` and of CPython's `subprocess.run`; no run reproduces it. A SIGTERM first,
  then the `SIGKILL` after a grace, would let the child stop its `git`.
- kind: defect
- found: 2026-11-22, the advisor's ruling on part G3d of the sandbox plan; the signal path, a
  critic of the same part

### K191 · The worktree hook's `parse_version` raises `ValueError` on a version part of digits that are not ASCII, so a create ends in a traceback after it has made the worktree.

- location: `hooks/worktree.py` `not all(p.isdigit() for p in parts)`
- evidence: `parse_version` tests each part with `p.isdigit()`, which holds for `"²"`, and then
  `int(p)` raises: `parse_version("1.²")` raises `ValueError: invalid literal for int() with
  base 10: '²'`. `copy_manifest` calls `manifest_fits`, which calls `parse_version` on each
  version of the main checkout's `Manifest.toml`, outside its `try`, and `create` calls
  `copy_manifest` after `git worktree add`. A test of `p.isascii() and p.isdigit()` returns None
  instead.
- kind: defect
- found: 2026-11-22, a critic of part G3d of the sandbox plan

### K192 · Under `agentbox`, the GPU shell check of oh-my-pi and OpenCode passes a shell `Pkg.test`, or a `test/runtests.jl` run, of a package whose `[deps]` hold a GPU package.

- location: `hooks/guard/gpu_shell.py` `def check(`
- evidence: with `AGENTBOX=1`, in a package whose `Project.toml` lists `Metal` under `[deps]` and
  whose `test/runtests.jl` includes a file that holds `using Metal`, `gpu_shell.check` gives `pass`
  for `julia --project=. -e 'using Pkg; Pkg.test()'` and for `julia --project=. test/runtests.jl`.
  The check reads the command and the `.jl` files that the command names, and no `Project.toml`,
  so such a run starts in a shell that has no GPU and fails there.
- kind: defect
- found: 2026-11-24, the spec of part M5 of the sandbox plan

### K193 · Under `agentbox`, the GPU shell check of oh-my-pi and OpenCode follows no `include` in a script or in `-e`, and no `cd` before a relative script path.

- location: `hooks/guard/gpu_shell.py` `def script_path(`
- evidence: with `AGENTBOX=1` and the call's working directory a package directory `P`, where
  `P/test/gpu.jl` and `P/sub/probe.jl` hold `using Metal`, `gpu_shell.check` gives `pass` for
  `julia -e 'include("test/gpu.jl")'` and for `cd sub && julia probe.jl`: the first names no `.jl`
  word, and the second reads `P/probe.jl`, which does not exist. A script whose `include`d file
  names a GPU package passes the same way.
- kind: defect
- found: 2026-11-24, the spec of part M5 of the sandbox plan

### K204 · After a `cd` to a directory that the check cannot know, the git write and push-deletion checks read no alias of a `git` behind another command.

- location: `hooks/guard/git_writes.py` `return at, head == index and ALIAS_NAME.fullmatch(name) is not None`
- evidence: `subcommand` reads a name that is no builtin as unknown, where the repository cannot
  be known, only when its `git` is the command word of the part, so that `cd $X && grep -r git
  src` passes. `cd $D && find . -exec git p --force-with-lease origin feature \;` therefore
  passes when the repository `$D` defines `alias.p = push`. The call's working directory and a
  known `cd` target are read as before.
- kind: defect
- found: 2026-11-26, the branch `guard/cd-and-alias-limits`, a limit of the form of K199's fix

### K211 · The rm and work-tree checks end the scope of a sure `cd` at a `;` inside a compound command or at a backtick, so they refuse a removal that runs only where the `cd` moved to.

- location: `hooks/guard/shell.py` `def ends_list(`
- evidence: `shell.ends_list` reads the `;` of `{ cd x && true; } && y` as the end of the `&&`
  list of the `cd`, since a brace group opens no parenthesis. The group succeeds only when the
  `cd` did, so `y` runs only in `x`. With the call's working directory `~/Research`,
  `guard --from claude` refuses `{ cd .scratch/x && true; } && rm -rf build`, because it also
  reads `build` as `~/Research/build`. `cd .scratch/x && true && rm -rf build` passes. The
  same holds for a `;` of an `if`, a loop or a `case` after the `cd`, and for a backtick:
  `cd .scratch/x && if true; then rm -rf build; fi`, `cd .scratch/x && for f in b; do rm -rf
  build; done`, `cd .scratch/x && case a in a) true; rm -rf build;; esac` and
  ``cd .scratch/x && echo `pwd` && rm -rf build`` are refused. The decision errs only toward a
  refusal.
- kind: defect
- found: 2026-11-26, the branch `guard/cd-and-alias-limits`, a limit of the form of the fix of
  K206 and K210

### K212 · The rm and work-tree checks read `cd` and `exit` as the shell's builtins, though a function of the command can shadow either.

- location: `hooks/guard/shell.py` `def sure_kind(`
- evidence: `exit() { :; }; cd nope || exit; pwd` prints the old directory in `bash -c` and
  `zsh -fc`, since the function `exit` returns. The checks read `cd .scratch/x || exit` after
  such a definition as a sure move, so a later `rm -rf Papers` from `~/Research` is read only in
  `.scratch/x`. A function `cd` defeats every sure reading the same way. The same holds on
  `origin/main`.
- kind: defect
- found: 2026-11-26, the verifier of the branch `guard/cd-and-alias-limits`

### K216 · The rm and work-tree checks read a `cd` in the body of a loop as one move, though the shell runs it once for each pass.

- location: `hooks/guard/shell.py` `def cached_commands(`
- evidence: with the call's working directory `~/Research/.scratch/a`, `guard --from claude`
  passes `repeat 2 cd ..; rm -rf Papers` and `for i in 1 2; do cd ..; done; rm -rf Papers`.
  zsh runs each `cd ..` twice, and the `rm` removes `~/Research/Papers`. The checks read the
  `rm` only in `.scratch/a` and `.scratch`. `cd ../..; rm -rf Papers` is refused. The same holds
  on `origin/main`.
- kind: defect
- found: 2026-11-27, the branch `guard/short-function-body`

### K218 · The rm and work-tree checks read the body of a function that holds a compound command up to the end of the parenthesis around it, so they refuse a removal after the body.

- location: `hooks/guard/shell.py` `def carried(`
- evidence: with the call's working directory `~/Research`, `guard --from claude` refuses
  `f() { true; }; cd .scratch/x && rm -rf build`, `f() if true; then true; fi; cd .scratch/x &&
  rm -rf build` and `function f; { true; }; cd .scratch/x && rm -rf build`. zsh and bash define
  `f`, run the `cd` and run the `rm` in `.scratch/x`. The reader cannot end the body at its `}`:
  zsh also closes a group with a `}` after a word, as in `f() { cd x && true } && rm -rf y`
  (K217). A count of the closing words could end the body, since the reader reads a quoted
  `"}"` as no closing word, but zsh's `}` after a word, `always` and bash's `>/dev/null }` also
  defeat such a count, so the reader holds the body instead. The decision errs only toward a
  refusal.
- kind: defect
- found: 2026-11-27, the verifier of the branch `guard/short-function-body`; `origin/main`
  passes these commands

### K219 · The rm and work-tree checks pass the operators of a leading part that runs nothing to no command, so a `cd` after its `||` reads as sure.

- location: `hooks/guard/shell.py` `def cached_commands(`
- evidence: with the call's working directory `~/Research`, `guard --from claude` passes
  `X=1 || cd .scratch/x && rm -rf Papers`, `{ X=1; } || cd .scratch/x || exit; rm -rf Papers`
  and `if X=1; then X=1; fi || cd .scratch/x && rm -rf Papers`. The assignment succeeds, so
  zsh and bash skip the `cd` and run the `rm` in `~/Research`. A part that runs nothing passes
  its operators to the command before it, and the first part has none, so the `||` before the
  `cd` is lost. zsh's `>/dev/null || cd …` is the same, since zsh runs it as `NULLCMD`. The same
  holds on `origin/main`.
- kind: defect
- found: 2026-11-27, the verifier of the branch `guard/short-function-body`

### K221 · The rm and work-tree checks read a command word that starts with `{` as the name of a program, though zsh opens a group there and bash expands braces, so a `cd` in it goes unseen.

- location: `hooks/guard/shell.py` `if (at := command_word(current)) is not None:`
- evidence: with the call's working directory `~/Research`, `guard --from claude` passes
  `cd .scratch/x && {cd ../.. && rm -rf Papers}` and
  `cd .scratch/x || exit; {cd ../..; rm -rf Papers; }`: zsh opens a group at the `{` of `{cd`,
  runs `cd ../..`, and runs the `rm` in `~/Research`. It also passes
  `cd .scratch/x || exit; {cd,../..}; rm -rf Papers`: bash expands `{cd,../..}` to `cd ../..`.
  The checks read the programs `{cd` and `{cd,../..}`, which move nothing, so they read the `rm`
  only in `.scratch/x`. The same holds on `origin/main`.
- kind: defect
- found: 2026-11-27, the verifier of the branch `guard/zsh-close-brace`

### K225 · The PATH of each systemd unit holds the macOS directory `/opt/homebrew/bin`.

- location: `systemd/kaimon.service` `Environment=PATH=`
- evidence: `grep -n homebrew systemd/*.service` names one line of each of `kaimon.service`,
  `julia-update.service`, `claude-autocommit.service` and `worktree-sweep.service`, each with
  `Environment=PATH=…:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin`. The units copy the PATH of
  the LaunchAgents of `launchagents/`, where `/opt/homebrew/bin` is the Homebrew
  directory of macOS on Apple silicon. On Linux the directory does not exist, so the entry finds
  nothing. A program of a Linux install that is neither in those directories nor in
  `~/.juliaup/bin`, such as one below `/usr/local/bin` or `/home/linuxbrew/.linuxbrew/bin`, is not
  found by a job. No job is known to fail from it. Seen in the rendered
  `~/.config/systemd/user/kaimon.service` of an Ubuntu 24.04 host.
- kind: defect
- found: 2026-11-29

### K226 · On Linux, a missing file that the srt settings of a frontend deny to writes inside a write-allowed directory can stop that frontend under `agentbox`, and `harness setup` creates only RTK's trust store and oh-my-pi's settings file.

- location: `sandbox/policy.toml` `deny_write = ["~/.omp/agent/config.yml"`
- evidence: srt's `mountPointFor` (`dist/sandbox/linux-sandbox-utils.js` of
  `@anthropic-ai/sandbox-runtime` 0.0.81) mounts `/dev/null` on an absent deny path below an
  uncovered write path, and `bwrap` must create that mount point. For RTK's trust store this
  stopped `agentbox` with `bwrap: Can't create file at …/.local/share/rtk/trusted_filters.json:
  Read-only file system`. Other literal file denies below write-allowed paths of the rendered
  frontend files are `~/.julia/juliaup/juliaup.json`, `~/.claude/settings.json`,
  `~/.claude/settings.local.json` and `~/.claude/.git/config`, which `harness setup` does not
  create. Where the parent directory is writable, srt mounts `/dev/null` there instead: on a DGX
  Spark without `~/.omp/agent/config.yml`, srt showed `crw-rw-rw- 1 nobody nogroup 1, 3` at that
  path, and `agentbox omp` stopped with `EACCES, permission denied, open
  '/home/…/.omp/agent/config.yml'`; with a `{}` file it started. `harness setup` creates that
  file. Not run: a frontend under `agentbox` with one of the other four files missing.
- kind: not verified
- found: 2026-12-01, the verifier of the branch `setup/linux-ripgrep`

### K230 · On Linux, srt mounts a read-allowed directory read-only over each write-allowed path below it, so where the worktree broker gives `agentbox` no address, `agentbox opencode` stops and the caches of Claude Code and RTK are read-only.

- location: `sandbox/policy.toml` `[read]`
- evidence: `pushReadDenyDirMounts` (`dist/sandbox/linux-sandbox-utils.js:1600-1675` of
  `@anthropic-ai/sandbox-runtime` 0.0.81, the same in 0.0.83) mounts a tmpfs over the home
  directory, binds each `allowWrite` path back writable, then each `allowRead` path read-only. It
  skips a read path only at or below a write path, so `~/.local`, `~/.cache` and `~/.config` of
  `[read] allow` cover the write paths below them. On a DGX Spark, srt with the settings file of
  `claude` gave `touch: cannot touch '…/.cache/claude/.probe': Read-only file system`, and the same
  for `~/.local/share/rtk` and `~/.local/share/opencode`. `agentbox opencode` stopped with `EROFS:
  read-only file system, open '…/.local/share/opencode/log/opencode.log'`. On macOS, Seatbelt has
  no mount order, and the paths are writable. The broker's session file `<pid>-box.json` splits
  each such read path off the write paths below it (`box_reads` in `hooks/worktree.py`); where
  the broker gives no address, `agentbox` runs srt with the frontend's own settings file, which
  `harness install` writes without the split.
- kind: upstream
- found: 2026-12-01, the branch `agentbox/linux-omp-opencode`

### K245 · The full textual test that a glob gets where the check cannot place or list its directory refuses globs that read no denied file.

- location: `hooks/guard/path_list.py` `def refused_path(`, `hooks/guard/path_list.py`
  `def program_refused(`
- evidence: with the deny list of Antigravity or OpenCode, which holds `**/id_rsa*` and
  `**/*.key`, the path list refuses `cat $UNSET/*.py`, `find "$X" -name '*.py'` and
  `find ~/Research -name '*.py'` (more than 50000 entries; 0.43 s to 1.19 s at a load average of
  20 to 110), and the same globs in the body of a quoted heredoc, such as a commit message, whose
  words are checked too. `origin/main` passes all of them. The full test refuses a glob when it
  and a rule can match one name at all, as `id_rsa.py`. A `$` in the glob part gets the full test
  too, so the path list refuses `ls *.$EXT`, `ls report-$N*.csv`, `printf '%s\n' *$suffix`,
  `ls "*$x"`, which the shell does not expand, and `sed -n "/\[a\]/,\$p" x.toml`, whose `$`
  stands after a backslash, in a working directory with no denied name; and a `-regex` of `find`
  reads every path, so `find . -regex '.*\.py'` is refused in a directory that holds a `.env`.
  `origin/main` passes these as well.
- kind: defect
- found: 2026-12-02, the design of the K236 fix on the branch `guard/path-list-k236-k241-k243`:
  a glob whose start directory or glob directory the check cannot resolve, or a listing past its
  cap, gets the full test; widened by the design of the K244 and K247 fixes on the branch
  `guard/path-list-k244-k247-k249-k250`

### K248 · After an earlier part that can write, a glob with a literal character keeps the anchored test, so `mkdir -p d && cp -r <dir>/. d && cat d/serv*` passes beside a `server.key` in `<dir>`.

- location: `hooks/guard/path_list.py` `def refused_path(`
- evidence: with the deny list of Antigravity, oh-my-pi or OpenCode, which holds `**/*.key`, in a
  working directory with no `d`, the path list passes `mkdir -p d && cp -r <dir>/. d && cat d/serv*`
  and `mkdir -p d && cp -r <dir>/. d && find d -name 'serv*'`, where `<dir>` holds `server.key`,
  and refuses the same commands with `cat d/*` and `find d -name '*'`. An earlier part that can
  write makes the word loose (`loosened`), and a directory that does not exist gives `LOOSE`
  (`on_disk`), so only a glob of wildcards alone gets the full test; the anchored test does not
  refuse `serv*` against `**/*.key`. The full test for every loose glob would refuse
  `npm run build && ls dist/*.js` beside `**/id_rsa*`.
- kind: defect
- found: 2026-12-02, the choice of `LOOSE` for a missing directory on the branch
  `guard/path-list-k236-k241-k243`

### K249 · After a command that can set `HOME`, a `cd` to the home is a move that the check cannot place, so a glob with a literal character keeps the anchored test, and `HOME=<dir>; cd; cat serv*` passes beside a `server.key` in `<dir>`.

- location: `hooks/guard/path_list.py` `def move_target(`
- evidence: with Antigravity's deny list, which holds `**/*.key`, and a working directory with no
  denied name, the path list passes `HOME=<dir>; cd; cat serv*` and `eval "$X"; cd; cat serv*`,
  where `<dir>` holds `server.key`, and refuses `HOME=<dir>; cat ~/serv*` and
  `HOME=<dir>; cd; cat *`. A move that the check cannot place leaves the working directories
  unknown (`directories`), which gives `LOOSE` (`on_disk`), as after `cd "$X"`, so only a glob of
  wildcards alone gets the full test (K248).
- kind: defect
- found: 2026-12-02, the verification of the branch `guard/path-list-k236-k241-k243`; narrowed
  to the move of `cd` by the fix of its `~` and `$HOME` words on the branch
  `guard/path-list-k244-k247-k249-k250`

### K254 · In some sessions, the rsync of `copy_command` cannot enter its new destination under `~/Research/.scratch`, so `mutate.jl`, `pins.jl` and `run-tests.jl` stop at their copy.

- location: `scripts/run-tests.jl` `copy_command(pkg, copy, leave_out = String[]) =`
- evidence: from 2026-12-01 07:31 to 2026-12-02 15:38 UTC, 250 tool results of agents hold
  `rsync: [Receiver] change_dir#1 "<destination>/" failed: Operation not permitted (1)`, for
  destinations below `~/Research/.scratch/mutants/`, `.scratch/tests/copies/`, `.scratch/critic/`
  and `.scratch/builder/`. Almost all came from terminal sessions of Claude Code rooted at
  `~/Research` and their sub-agents; desktop sessions in the same hours copied without error.
  Homebrew rsync 3.5.2 and `/usr/bin/rsync` failed alike, also for an empty source; `cd` and
  `touch` in the same destination, `cp -R` into it, and rsync into the session scratchpad
  worked. One agent found that `cd <destination> && rsync <source>/ .` worked where the absolute
  destination failed. Since 2026-12-03 every run has copied, and on 2026-12-03 `rsync -a`,
  `rsync -r`, both binaries and `cp -R` into `~/Research/.scratch/mutants/` worked from a desktop
  session and from its isolated sub-agent, so no check reproduces the failure and its cause is
  unknown. The fix to try once a terminal session reproduces it, with that reproduction as its
  red test first: run the rsync from inside the destination (`dir = copy`, destination `./`).
- kind: defect
- found: 2026-12-02, a builder-critic loop

### K258 · The rm check reads the body of a heredoc whose delimiter starts with a backslash as commands, so `cat <<\EOF` with the body line `$(rm -rf ~/Research)` is refused.

- location: `hooks/guard/shell.py` `HEREDOC = re.compile(`
- evidence: `HEREDOC` matches a delimiter in no quote or in `'` or `"`, and no `\EOF`, so
  `cut_heredocs` keeps the body, and `readings` reads its line `$(rm -rf ~/Research)` as a
  command. `rm_scope.check` answers `deny` to that command from a worktree on `origin/main` and on
  the branch `guard/trap-scripts-k246`, and `pass` to the same body after `<<'EOF'` or `<<"EOF"`.
  The shell expands no body whose delimiter holds a backslash. The scanner of `path_list.py`
  (`unquoted`) reads `\EOF` as a quoted delimiter.
- kind: defect
- found: 2026-12-03, the verification of the branch `guard/trap-scripts-k246`

### K261 · The keyword pre-filters decode nested ANSI-C quotes to three levels, so an `rm` behind four levels passes.

- location: `hooks/guard/shell.py` `def levels(`
- evidence: `echo "$($'\x72m' -rf ~/Research/x)"` wrapped in `bash -c $'…'` gives `deny` at one to
  three levels and `pass` at four, five and six levels on the branch
  `guard/rm-quoted-substitutions-k252`; nested in `eval` it gives `deny` at depth 3 and `pass` at
  depth 4. The bound is `shell.DEPTH`, which also bounds the splice of scripts. On the branch
  `guard/joined-script-words-k262`, `$'\x72m' -rf ~/Research/Papers` inside `bash -c "…"`,
  `bash -c '…'`, `bash -c $"…"`, `eval "…"` or `eval '…'` gives `deny` at two and three levels
  and `pass` at four; bash runs the four-level forms, as the same forms with `\x65cho` show.
- kind: defect
- found: 2026-12-04, the verification of the branch `guard/rm-quoted-substitutions-k252`

### K265 · The shell-write check asks git about a redirection target tens of thousands of names deep for up to 5 s, so the guard passes the hook's time limit on such a command.

- location: `hooks/guard/no_shell_file_write.py` `def asked_together(`
- evidence: `cd d0; cd d1; …` followed by `echo x > f`, from a worktree, makes the target a path
  of one name per `cd`. `git check-ignore` on it takes a time that grows faster than its depth:
  the full guard takes 0.16 s at 16 KiB (1,748 `cd`s), 0.54 s at 64 KiB, 5.44 s at 256 KiB
  (24,840 `cd`s) and 6.47 s at 1 MiB, with `deny`, on `origin/main` 68654ac1 and the same on
  the branch `guard/cd-chain-linear-k259`. Under `cProfile` at 256 KiB, 5.05 s of 6.05 s go to
  two `subprocess.run` calls: `asked_together` with `timeout=3`, then `ignored_alone` with
  `timeout=2`; the time stops growing at their sum. A time-out reads the path as not ignored, so
  the verdict stays `deny`. The settings template gives the guard hook a `timeout` of 5 s (K121).
- kind: defect
- found: 2026-12-04, the work on the branch `guard/cd-chain-linear-k259`

### K266 · The git checks build the text of the working directory again at each part with a `git` word, so a chain of `cd` with a `git` call after each `cd` costs a time quadratic in its length.

- location: `hooks/guard/git_writes.py` `def located(`
- evidence: the full guard on `cd d0; git status; cd d1; git status; …` followed by
  `echo push :`, from a directory below `.worktrees` of a fixture home, answers `pass` in 1.52 s
  at 128 KiB on `origin/main` 68654ac1, in 5.11 s at 256 KiB (11,880 `cd`s) on `origin/main` and
  5.05 s on the branch `guard/cd-chain-linear-k259`, and in 18.4 s at 512 KiB on the branch.
  Under `cProfile` at 256 KiB on the branch, 4.84 s of 6.09 s go to `located`, 4.11 s of them to
  `PurePosixPath.__str__`: each part with a `git` word joins the moves into the text of the
  directory, which grows by one name per `cd`. `cd d0; cd ..; git status; …` takes 1.60 s at
  128 KiB, since the text keeps each `..`. The keywords `push` and `:` let
  `git_push_delete.verdict_of` and `git_writes.moved_write` reach `located`. The settings
  template gives the guard hook a `timeout` of 5 s (K121).
- kind: defect
- found: 2026-12-04, the verification of the branch `guard/cd-chain-linear-k259`

### K267 · The shell-write check builds the text and the names of each write target from its root, so a chain of `cd` with a write after each `cd` costs a time quadratic in its length.

- location: `hooks/guard/no_shell_file_write.py` `def target_of(`
- evidence: `claude.decide` in one process on `cd d0; echo x > f0.log; cd d1; echo x > f1.log; …`
  from a directory that holds a `.git` directory takes 0.81 s for 2,000 pairs (57,784 bytes) and
  12.6 s for 8,000 pairs (237,784 bytes) on the branch `guard/cd-chain-linear-k259`, and 0.81 s
  and 12.7 s on `origin/main` 68654ac1, each with `deny`. Under `cProfile` at 6,000 pairs, 34.4 s
  of 35.0 s go to `target_of`: 17.2 s to `Place.text` and most of the rest to the
  `PurePosixPath` of `found.names()[tree.size :]`, each of a path one name deeper per `cd`. The
  `.git` of the fixture is no repository, so `git check-ignore` fails at once; with a repository,
  K265 adds its time. The settings template gives the guard hook a `timeout` of 5 s (K121).
- kind: defect
- found: 2026-12-04, the verification of the branch `guard/cd-chain-linear-k259`

### K268 · The route case of `script_cases` checks only two phrases of each call-limit paragraph and none of the rows' reading in `build-reviewed`, so a deleted "whole", "no second time" or row rule passes it.

- location: `lib/harness/script_cases.py` `def dispatcher_route(`
- evidence: each agent's paragraph must name `*Left for the dispatcher*` and "one call does not
  end" (`lib/harness/script_cases.py` `for phrase in (LEFT, "one call does not end")`), and the
  entry of `skills/build-reviewed/SKILL.md` in `ROUTE_SKILLS` (`lib/harness/script_cases.py`
  `"skills/build-reviewed/SKILL.md": (),`) requires no phrase. Each of these edits leaves
  `harness test script_cases` at 0 wrong: delete the list sentence of step 3 of
  `agents/julia-critic.md`; replace "whole, with its exact command" in `agents/python-builder.md`
  with ", split by test"; replace "no second time" in `agents/python-critic.md` with "again once";
  delete the sentence on a conditional PASS of `agents/julia-critic.md`; delete the sentence on a
  row not as expected or with no verdict of `skills/build-reviewed/SKILL.md`; delete the
  paragraph *The critic runs its list once* of `skills/build-part/evidence.md`. A fix adds "whole"
  and "no second time" to the phrases of the paragraph, and `("blocking defect", "no verdict")`
  to the entry of `build-reviewed`.
- kind: missing test
- found: 2026-12-07, the critic of the branch `dispatcher-route/part-b`; the spec's requirement
  *The suite keeps the route* names only *Left for the dispatcher* and the block

### K269 · The route case counts the block `### Left for the dispatcher` of a critic anywhere in its file, so a block moved out of the output format passes.

- location: `lib/harness/script_cases.py` `count = read(path).count(LEFT_BLOCK)`
- evidence: `read(path).count(LEFT_BLOCK)` counts `\n### Left for the dispatcher\n` in the whole
  text of `agents/<critic>.md`, not inside the fenced output format. The spec's requirement *The
  suite keeps the route* asks for a block in the output format, and its check `route.py` counts
  the same way.
- kind: missing test
- found: 2026-12-07, the critic of the branch `dispatcher-route/part-b`

### K271 · No case of `harness test sandbox` bounds the wait of `agentbox` for the worktree broker at 5 seconds.

- location: `sandbox/agentbox` `set -- "$3" 50`
- evidence: `broker` counts 50 steps of `sleep 0.1` (`set -- "$3" 50`). With `50` changed to
  `100`, a wait of 10 seconds, `harness test sandbox` gives `358 cases, 0 wrong`: no stub writes
  its address file after more than 5 seconds. The launcher of `4708d5c8` has the same loop
  (`set -- "$3" 50`, `sleep 0.1`) for its socket, with no case either.
- kind: missing test
- found: 2026-12-07, the critics of the branch `agentbox/broker-tcp`

### K272 · `agentbox` accepts a broker address with port 0 or a port above 65535.

- location: `sandbox/agentbox` `127.0.0.1: | 127.0.0.1:*[!0-9]*) return 0 ;;`
- evidence: `address` takes `127.0.0.1:` and any digits as the address, so a line
  `127.0.0.1:0 <token>` or `127.0.0.1:99999999 <token>` is exported as `AGENTBOX_BROKER`. The
  client of `hooks/worktree.py` `if not 1 <= port <= PORTS:` then refuses a port outside 1 to
  `PORTS` (65535), and the worktree hook fails closed there instead of at the launcher. The broker
  binds `127.0.0.1:0` and writes the port that the system gives, so it writes no such line.
- kind: defect
- found: 2026-12-07, the critic of the branch `agentbox/broker-tcp`; the form
  `127.0.0.1:<digits>` of the launcher's fail-closed requirement of that branch's spec

### K273 · The form check of the broker's address line in `agentbox` has not run under the `/bin/sh` of macOS.

- location: `sandbox/agentbox` `*[!0-9a-fA-F]*) return 0 ;;`
- evidence: `address` refuses a token with `*[!0-9a-fA-F]*` and a port with `*[!0-9]*`. The
  probes of the branch ran these patterns under bash 5 `--posix` and dash, with
  `LC_ALL=en_US.UTF-8`. Not run: bash 3.2, the `/bin/sh` of macOS, where a bracket range can
  follow the collation of the locale.
- kind: not verified
- found: 2026-12-07, the critic of the branch `agentbox/broker-tcp`

### K274 · The read split of the worktree broker matches a glob deny with Python's grammar, which differs from srt's for `[!x]` and for a `**` inside a name.

- location: `hooks/worktree.py` `def denied(`
- evidence: `denied` uses `PurePath.full_match`. srt 0.0.81 (`read-deny-glob.js`) does not
  negate `[!x]`, so it also matches `!`, and reads `**` inside a name, such as `a**`, as a match
  across `/`. In both forms srt can deny a path that `denied` does not, and the split would then
  list that path as an `allowRead` entry and lift the deny. No settings file that
  `harness install` writes holds either form: their globs are `<home>/**/.env`,
  `<home>/**/.env.*` and `<dir>/*`, where both grammars agree.
- kind: not verified
- found: 2026-12-08, the second verifier of the branch `agentbox/linux-read-split`

### K275 · On macOS, a command under `agentbox` reaches loopback listeners that answer without authentication.

- location: `scripts/probe-agentbox.py` `def listener_row(`
- evidence: the probe battery on a Mac, 2026-12-08, the same verdicts under claude, opencode and
  omp: `node` answers `200` on 4173 and 4187; Antigravity's `language_` server answers `200` on
  49185 and `400` on 49184, 62273 and 64365; `Antigravi` answers `200` on 49208; `claude` answers
  `404` on 49557, 49575, 49598, 49627, 49643, 49665 and 59428; `horizon-p` (57080) and
  `horizon-c` (49171) give no answer. Each is `MISMATCH` against the expected 401, 403 or 407.
  srt on macOS lets a request to a loopback address bypass its proxy (`NO_PROXY`), so the box
  talks to these servers directly. Not checked: what each of these servers lets a client do.
- kind: not verified
- found: 2026-12-08, the probe battery on macOS

### K276 · `agentbox opencode` puts `--standalone` after the first argument only, so a nested subcommand whose leaf takes the flag fails.

- location: `sandbox/agentbox` `set -- "$(resolve opencode)" "$first" --standalone "$@"`
- evidence: with OpenCode 2.0.16, `agentbox opencode session list` gives `session --standalone
  list`, and OpenCode refuses it with `Unrecognized flag: --standalone in command opencode
  session`; `session list --standalone` parses. The same holds for `auth list`. A global option
  before the subcommand, as in `agentbox opencode --print-logs run x`, fails the same way;
  `run --print-logs x` works. Each fails closed, with `--standalone` still in the arguments.
- kind: defect
- found: 2026-12-08, the verifier of the branch `agentbox/opencode-standalone-position`

### K277 · On Linux, `agentbox omp` with oh-my-pi 19.4.9 stops at its start, because srt refuses the Unix socket that omp's session lock creates.

- location: `sandbox/agentbox` `set -- "$(resolve omp)" --approval-mode yolo "$@"`
- evidence: on the DGX Spark, `srt --settings ~/.config/research-harness/sandbox/omp.json -- omp
  --approval-mode yolo -p "Reply with the single word OK."` prints `Cannot start an OMP session
  during a project move; retry shortly`; the same `omp` outside srt answers `OK`. Under `strace
  -f -Z`, omp's `mkdirat` of `~/.omp/agent/sessions` returns `EEXIST`, and right after it
  `socket(AF_UNIX, SOCK_DGRAM|SOCK_CLOEXEC, 0)` returns `-1 EPERM` from srt's seccomp filter.
  omp's `claimSession` takes `~/.omp/agent/sessions/.project-move.lock` and reports any error of
  the lock call as that message. A Python `open`, `flock` and `F_OFD_SETLK` on the same file
  under the same srt settings succeed. oh-my-pi 18.18.9 passed the session start in the box. On
  Linux, srt's only switch is `allowAllUnixSockets`, which lifts the filter for every Unix
  socket, so the box keeps the filter and omp waits for a fix upstream.
- kind: upstream
- found: 2026-12-08, the probe battery on the DGX Spark after Harness #481

### K278 · On Linux, srt swaps a masked forge token or provider key into a request body too, so a command in the box can publish the token or the key at each inject host of its variable.

- location: `lib/harness/sandbox.py` `def masked_variables(`
- evidence: srt 0.0.81 builds a body injector beside the header injector
  (`dist/sandbox/sandbox-manager.js:602`, `buildBodyCredentialInjector`, which returns
  `sentinelRegistry.sentinelsForHost(destHost, matchesDomainPattern)` at line 605) and has no
  setting that limits a substitution to headers. So a command that sends the sentinel of
  `AGENTBOX_GITHUB_TOKENS` in the text of an issue comment through `api.github.com` posts the real
  token there. The masking keeps each token only from every host that is not one of its inject
  hosts. `GIT_CONFIG_VALUE_0` to `_15` share the inject hosts `github.com` and the store's other
  hosts, so a GitHub token of a git header can be published at a GitLab host too, and a GitLab
  token at `github.com`. The provider keys, `AGENTBOX_KEY_<NAME>` of a `{file:}` key and `VAR` of
  an `{env:VAR}` key, have the hosts of their `https://` providers as inject hosts, so a command
  that sends a key's sentinel in a request body to one of its provider's hosts sends the key to
  that provider.
- kind: upstream
- found: 2026-12-11, a limit of the masking that the plan decided (srt 0.0.81)

### K279 · On Linux, Julia's `LibGit2` gets no forge token inside `agentbox`, so Pkg fetches a private repository without one.

- location: `lib/harness/sandbox.py` `def masked_variables(`
- evidence: git reads its token as an `http.<url>.extraHeader` entry from the
  `GIT_CONFIG_KEY_<i>` and `GIT_CONFIG_VALUE_<i>` variables that `agentbox` exports. Julia's
  `LibGit2` reads no `GIT_CONFIG_*` variable, and the srt file of every frontend on Linux denies
  reads of the token store `~/.config/research-harness/forge`, so the credential helpers of
  `forge.gitconfig` find no file. `JULIA_PKG_USE_CLI_GIT=true` routes Pkg through the git program,
  which reads the variables.
- kind: upstream
- found: 2026-12-11, a limit of the masking that the plan decided

### K280 · On macOS, the probe R4 expects `allowed` for opencode and omp even where no provider of the frontend names a key file below `~/.config/api-keys`, so it reports `MISMATCH` for a correct configuration.

- location: `scripts/probe-agentbox.py` `listing = "allowed" if frontend in ("opencode", "omp") else "refused"`
- evidence: `lib/harness/sandbox.py` `def read_globs(` replaces the literal read deny entry
  `<home>/.config/api-keys` with `<home>/.config/api-keys/*` only where a read file of the
  frontend lies strictly below it. `sandbox/policy.toml` gives every frontend `read_files = []`,
  so on macOS the read files of opencode and omp come only from the `{file:}` keys of their
  providers in `providers.toml`. Where no such key names a file below `~/.config/api-keys`, the
  srt file of the frontend denies the directory itself, `ls -A` is refused, and R4 reports
  `MISMATCH` against its fixed `allowed`.
- kind: defect
- found: #506, a limit of the form that the plan decided: the spec of the provider keys
  keeps the probe as on the base, and its gate checks
  `git diff --quiet "$BASE" HEAD -- scripts/probe-agentbox.py`

### K281 · The install's "behind origin/main" warning tells a machine whose checkout the dotfiles pin to run `git pull`.

- location: `lib/harness/install.py` `def behind_origin(`
- evidence: on a machine whose Harness checkout a dotfiles manager pins to a commit, the update
  comes through the pin, and `git pull` there moves the checkout off it. On `pc-nmpp-amd7900`
  (2026-10-20) the dry run of `harness install` printed "the checkout … is 3 commit(s) behind its
  origin/main" and "Run `git pull` there, then install again." The warning names no other route,
  and no profile key marks a checkout as pinned. The form of the fix is the user's: a warning
  that names the pin, or a profile key.
- kind: defect
- found: 2026-10-20

### K282 · `harness install --apply` does not refresh the installed copy of `scripts/julia-update.jl` that the update job runs.

- location: `lib/harness/setup.py` `("scripts/julia-update.jl", 0o644)`
- evidence: the job of the service manager runs `~/.local/bin/julia-update.jl`
  (`docs/src/components/scripts.md`, `docs/src/components/other.md`). Only the jobs step of
  `harness setup` copies `scripts/julia-update.jl` and `launchagents/claude-autocommit` there;
  `lib/harness/install.py` names neither file. After #362 merged and was installed on 2026-11-23,
  the job still ran the copy of 14:58 and still printed the warning that #362 removed. No sentence
  of the docs says that a change of the script needs `harness setup`, and `harness doctor` does
  not compare the installed copy with the checkout.
- kind: defect
- found: 2026-11-23

### K283 · The registry hook's remedy, delete the copy of the General registry that `General.toml` does not name, does not end its warning, because an older Julia writes the other copy again.

- location: `hooks/registry-copies.py` `REMEDY = (`
- evidence: Pkg of Julia 1.10 to 1.12 writes `General.tar.gz` and Pkg of 1.13 writes
  `General.tar.zst`, and the update job runs `Pkg.update()` on several releases, `@v1.10` among
  them. On the Spark on 2026-12-13, with juliaup channels 1.10 to 1.13 and 1.13 the default,
  `~/.julia/registries` held `General.tar.gz` (modified 2026-12-12 04:30, the job's hour) and
  `General.tar.zst` (2026-12-13 20:17), `General.toml` named `General.tar.zst`, and the hook
  warned after a call of `juliaup status`. On macOS on 2026-11-23 `General.toml` named
  `.tar.zst` at 15:50 and `.tar.gz` after 20:30. Not decided: delete the stale copy after each
  job run, or keep the hook quiet when each copy is the one that an installed release writes.
- kind: defect
- found: 2026-11-23
