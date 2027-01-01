# Changelog

## 2027-01

- **The edge catalogue of `build-part` holds two more classes of a type or an interface.** A wrapper
  that reads a method's defaults before a hook replaces the method passes on the defaults of the
  wrong one. A cache that is asked for in another element type than the problem's fails where its
  constructor takes one element type only. An automated review found both after critics had missed
  them.

- **The macOS and Windows jobs of `CI.yml` are optional checks.** `harness ci-protection` requires Julia `min` and `1` on Ubuntu and the doctests, and the jobs of each workflow that `test/ci-groups.toml` names, such as `Metal.yml`. `test-other` still runs and reports, but no merge and no merge queue waits for it. Run `harness workflows --apply`, commit the copies, and then run `harness ci-protection --apply` once to update the rulesets.
- **`build-part` and `build-reviewed` do not wait for optional macOS and Windows jobs.** A round and `gh pr ready` need every other CI job of the head, and a required macOS job such as `Metal` still counts. The waiter of a pull request is `gh pr checks --required --watch`. Two waits still cover the whole run, with its optional jobs: the one after a `build-reviewed` finish that pushes to `main`, and, in a frontend with no scheduler, the one for a job that counts and is not required.

- **The checklist for a type or an interface has five more edges, TI-56 to TI-60.** They cover a
  shared argument check tightened for one type, a change of a point detected by a proxy, a tree
  whose leaves share a counter through a partial reset, a host copy inside a device step, and a
  printed object that does not evaluate.

- **Allow `CLAUDE_CODE_ENTRYPOINT=claude-desktop-3p` in the Claude Code launcher check.**
  In Developer Mode with an API key, the Code tab of the Claude desktop app sets
  `CLAUDE_CODE_ENTRYPOINT` to `claude-desktop-3p` rather than `claude-desktop`. `hooks/guard/launcher.py`
  now accepts both exact values while still requiring `sandbox.enabled: true` in
  `~/.claude/settings.json`, `scripts/audit/report.jl` counts `main:claude-desktop-3p` dispatcher
  sessions alongside `main:claude-desktop`, and `hooks/probe.py` covers both positive and negative
  cases for the new entrypoint.

- **The edge catalogue of `build-part` gains two classes.** A page can state the selection rule of a
  source table falsely while each number on it is right, and a raised floor in `test/Project.toml`
  can need a raised floor in the package's own `Project.toml`, which only the Downgrade job shows.

- **A review or comment write through `gh api` asks when it holds an unquoted expansion.** The shell can
  turn `{-X,DELETE}` or `$X` into a method that the check does not see, so
  `gh api repos/<owner>/<repo>/pulls/3/comments -f body=x {-X,DELETE}` passed as a comment. The rule
  covers each write that passes in an own organisation as a review, a comment, a new issue or pull
  request, a branch update or a force-cancel. Quote the value, as in `-f body="$B"`, or pass
  `-F body=@<path>`; a quoted body can hold any character. In any other `gh api` or `glab api` call,
  only a word that starts with an unquoted brace list asks.
- **The `gh api` check reads a call that `find -exec` or `parallel` runs.**
  `find . -exec gh api -X PATCH repos/<owner>/<repo>/pulls/3 -f state=closed {} +` passed without a
  prompt, and so did a DELETE. The PATCH asks, and the DELETE is refused.
- **The `gh api` check reads the flags after a backtick in a body.** It ended a call at the first
  backtick, also in quotes, so ``-f body='a `b` c' -X DELETE`` passed as a comment. It is refused.
  A GraphQL review reply whose quoted text holds a backtick asked, and passes.

- **A local `git merge` in a checkout of an own GitLab group passes without a prompt.** The new
  optional profile key `gitlab_org` lists the groups, each as `<host>/<group>`, and a group includes
  its subgroups. The merge check read only GitHub organisations, so it asked for
  `git merge --no-edit origin/main` on the default branch of every GitLab checkout. The list counts
  for a merge only: a cherry-pick, a patch and a lease push in such a checkout still ask. Without
  the key, nothing changes.
- **A merge of `origin/main` or `origin/master` with `-m <message>` passes in an own repository.** A
  message only replaces the default one, so the merge is as plain as one with `--no-edit`. A merge
  of any other ref with a message still asks on a default branch.
- **`gh api -X PATCH repos/<owner>/<repo>/pulls/<n>` passes in an own organisation when `title` and
  `body` are its only fields.** `gh pr edit` is allowed but can fail on a GitHub error about classic
  projects, and the REST call that an agent makes instead asked each time. A PATCH that closes,
  reopens or retargets a pull request still asks, and so does one in a command that is not plain
  text, such as `-f body=$B` or a title with a character outside ASCII, or one that `gh` does not
  lead, as in `sh -c` or behind `xargs`: write such a body to a file and pass `-F body=@<path>`.
  A call with `--input <path>` passes only as the whole command.
- **A `gh api` call whose `--input` path starts with `~` or `=` asks.** The shell expands such a word,
  so the check could read another file than `gh` does. This holds for a GraphQL call too.
- **A remote URL with a `?`, `#` or `\` before an `@` no longer counts as an own GitHub repository.**
  Such a character can end the host, so `https://<other host>?@github.com/<org>/<repo>` could name
  another host. With such an `origin`, a lease push asks, and so do a merge, a cherry-pick and a
  patch outside a worktree.

- **The edge catalogue of `build-part` gains 24 classes from one plan on numerical methods.** The 21 of
  a numerical method are mostly about tests and studies that cannot see a fault: a condition tested at
  the start only, a verdict rule tested on complete tables only, a warm-up run at another size than the
  timed one. The 3 of a tool that reads files are underscores in a generated Markdown table, a commit
  read after the run, and a reader that stops early on a pipe under `pipefail`.

- **Consolidate `cd`/`pushd`/`popd` directory tracking and closed-grammar heredoc extraction.**
  Add stdlib-only `hooks/guard/dir_track.py` (defining `CdMove`, `StackMove`, `cd_move()`,
  `cd_target()`, `pushd_move()`, `popd_move()`, and `resolve_real()`) and reuse it across
  `rm_scope.py`, `no_shell_file_write.py`, `sandbox_semantics.py`, and `git_writes.py`, resolving
  `cd` flags (`-L`, `-P`, `-e`, `-@`, `-q`, `-s`, clusters, and `--`), `pushd --`, and `popd -n`
  (preserving physical `real`-mode resolution for explicit `cd -P`, retaining the prior directory
  alongside the moved target on dialect-dependent `cd` flags `-e`, `-@`, `-q`, and `-s` across
  `no_shell_file_write.py`, `rm_scope.py`, and `sandbox_semantics.py`, retaining the prior
  directory alongside `None` on unknown `cd` forms in `no_shell_file_write.py`, retaining a
  persistent unknown-stack sentinel on stack invalidation and retaining `None` when tracked
  directories overflow `DIRECTORIES` in `sandbox_semantics.py`), failing closed (`None`) on
  `cd -`, `cd -- -`, unknown flags, two-argument zsh `cd old new`, unresolved glob targets
  (`*`, `?`, `[`) in `resolve_real()`, and `cd -L` symlink divergence (`not dest.same(real)`) in
  `real`-mode trackers. Add
  `extract_heredocs(command, *, placeholder=None)` to `hooks/guard/shell.py` (supporting `<<\EOF`
  backslash-escaped identifier delimiters, detecting backslash-continued `<<` operators in
  `last_heredoc()`, splitting strictly on `\n`, and returning `None` on unsupported shell
  constructs), implement `cut_heredocs()` on top of it, and reuse it in
  `hooks/guard/no_shell_file_write.py` (running the unmodified raw scan when closed-grammar
  extraction returns `None`, detecting backslash-continued `<<` across unlexed segment splits,
  retaining both pre-heredoc `cwd`/variable snapshots and live `cd`/assignment updates with
  fail-closed overflow flags once an unparsed heredoc operator appears, and failing closed
  case-insensitively when `python` appears in an unparsed heredoc command, without removing lines
  before scanning) and `hooks/kaimon-note.py`
  (returning the command unchanged when `extract_heredocs()` returns `None`, preventing quoted or
  arithmetic shifts such as `1 << 2` from swallowing following commands).

- **Add `lib/harness/policy.py` and `tests/harness/policy.py` as the canonical security policy and
  cross-frontend invariant verifier.** The module defines typed secret read-deny and immutable
  control-path write-deny tables and compiles Antigravity URL grants, while its cases check Claude
  Code, OpenCode, oh-my-pi, Antigravity, macOS and Linux `srt` sandboxes, and Kaimon's `jobsandbox`
  against synthetic drift mutations.
- **Close six cross-frontend secret read-deny gaps across all four frontends and OS sandboxes.**
  `~/.config/anthropic/credentials`, `~/.gemini/jetski-standalone-oauth-token`,
  `~/.config/claudex/.claude.json`, `~/.gemini/config/mcp_config.json`, `~/.cache/gh`, and
  `~/.cache/kaimon/sessions.json` are read-denied across `settings/settings.proposal.json`,
  `settings/guard-paths.json`, and `adapters/opencode/opencode.jsonc`, while
  `~/.gemini/config/mcp_config.json` stays readable and write-denied inside `agentbox agy`.
- **Write-deny immutable control paths across `agentbox`, frontend guards, and Kaimon's daemon
  sandbox.** `sandbox/policy.toml`, `sandbox/daemon.toml`, `lib/harness/sandbox.py`,
  `hooks/guard/frontends/omp.py`, and `settings/settings.proposal.json` deny writes to seven
  control files below `~/.gemini/` in `agentbox agy`, `statusline-command.sh` and its `claudex`
  twin in `agentbox claude`, `models.yml` and `mcp.json` in `agentbox omp` and the oh-my-pi guard,
  and `~/Research/.kaimon/tools.json` across the frontends and Kaimon's daemon sandbox (via a new
  `deny_write_files` key in `sandbox/daemon.toml` emitting `(literal …)` in macOS SBPL and
  post-write `--ro-bind-try` in Linux `bwrap` with existing-parent pinning in `sandbox/jobbox`).
- **Absorb 24 public academic hosts into `settings/network.toml` and manage Antigravity URL grants
  through a sidecar manifest.** `settings/network.toml` adds 24 public academic and research hosts
  to `allow` (keeping the five existing subdomain entries alongside their parent domains);
  Antigravity emits `read_url`, `execute_url`, and `download_url` grants for `allow` hosts and
  `read_url` and `download_url` grants without `execute_url` for `fetch` hosts (withholding
  `execute_url` and `download_url` when a portless `deny` covers a descendant); and
  `~/.gemini/config/harness-grants.json` (written after `config.json`) tracks only harness-owned
  rules without adopting pre-existing user grants, so `harness install --apply` prunes removed
  managed grants while keeping all user-added grants.

- **Consolidate `git` global-option and `gh` Cobra/pflag guard parsers and fix `commands_of` cache
  and `GIT_*` selector gaps.** Add stdlib-only `hooks/guard/git_parse.py` (defining canonical
  `GLOBAL_VALUE` with `--config-env`, `--super-prefix`, and `--attr-source`, `ELSEWHERE`,
  `CONFIGURING`, `has_git_selector()`, `parse_global()`, and non-overlapping `git_invocations()`)
  and reuse it across `sandbox_semantics.py`, `rm_scope.py`, `no_blind_stage.py`,
  `agentbox_worktree.py`, `git_archive_output.py`, `git_writes.py`, `git_no_verify.py`, and
  `git_push_delete.py` (leaving `sandbox_lift.py`'s narrower `GIT_GLOBAL` allowlist unchanged).
  Extend inherited `GIT_DIR`, `GIT_WORK_TREE`, and `GIT_COMMON_DIR` selector checks
  (`has_git_selector()`) to `git rm` in `rm_scope.py` and to `git worktree remove --force` and
  `git push --force-with-lease` in `git_writes.py`, and skip overlapping `git` global-option
  headers (`index < covered`, preserving shell-substitution boundaries) in `git_writes.py`,
  `git_no_verify.py`, `git_push_delete.py`, and `agentbox_worktree.py` without gating fail-closed
  argument inspection on `command_index()`. Add stdlib-only `hooks/guard/gh_flags.py` and reuse it
  across `gh_api_writes.py`, `gh_pr_create.py`, and `gh_watch_interval.py`, recognising clustered
  short flags (`-wi 60`, `-wi60`, `-dR val`), `--` option termination, Cobra/pflag
  `--watch=false`/`0`/`f`/`F`/`False`/`FALSE` boolean values and rejection of leading-zero octal
  and oversized (>18-digit) intervals in `gh_watch_interval.py`, and `gh api -i=` unread handling
  in `gh_api_writes.py`.
  Include each `Quoted` token's `quote_at` offset in `hooks/guard/shell.py` `commands_of`'s LRU
  cache key so equal strings with distinct quote positions never collide.

- **Extract shared launcher shell helpers into `sandbox/lib.sh`.** `sandbox/agentbox` and
  `sandbox/claudex` now share `refuse_as`, `resolve`, `absolute`, and `reject_settings` from
  `sandbox/lib.sh` instead of duplicating `resolve()` and option/path checks, sourcing the sibling
  `lib.sh` first (`${0%/*}/lib.sh`, or `./lib.sh` on slashless invocation when `./$0` exists) with
  fallback to `~/.config/research-harness/sandbox/lib.sh` and exiting 2 with a diagnostic on stderr
  when neither exists, without assigning any top-level shell variable outside subshells.
  `lib/harness/sandbox.py` `plan_files()` installs `sandbox/lib.sh` at
  `~/.config/research-harness/sandbox/lib.sh` whenever any frontend is chosen.
- **Unify hostname, port, owner, and store-line validation across `network`, `forge`, and
  `agentbox`.** `lib/harness/network.py` defines `LOWER_LABEL` and `LOWER_HOST` (forbidding
  trailing hyphens in any label) and validates `deny` ports with `FRONTEND_PORT` and `MAX_PORT`
  (rejecting leading-zero ports such as `:080`, removing the literal `65536`, and dropping
  `network` from `[tool.ruff.lint.per-file-ignores]` in `pyproject.toml`, relating to `#866`).
  `lib/harness/forge.py` reuses `network.LOWER_HOST` and aligns `LINE` to reject `%` and NUL bytes
  in `<user>` and restrict `<token>` to `[A-Za-z0-9_.-]+`. `sandbox/agentbox` shares host, owner,
  NUL-byte, and store-line validation across `headers()`, `take()`, and `gitlab()`, rejecting
  trailing-hyphen host labels (`*[-.]` and `*-.*`), invalid owners, NUL bytes on line 1, and
  tokens outside `[A-Za-z0-9_.-]+`.

- **Consolidate shared adapter helpers in `frontends` and fold OpenCode `EXTRA:` paths.** Shared
  helpers for MCP configuration (`KAIMON_URL`, `kaimon_token`, `merge_mcp`, `lean_lsp_entry`),
  JSON/file reading (`json_value`, `json_object`, `read_regular`), path-list interpreter injection
  (`interpreted`), generated-agent headers (`generated_comment`), and model-table validation
  (`validate_council`, `validate_context_limits`) now live once in `lib/harness/frontends.py`, so
  the Claude Code adapter no longer cross-loads the Antigravity adapter. OpenCode's `EXTRA:`
  detection now folds paths with `install.fold()`, preventing false `EXTRA:` reports on case- or
  Unicode-normalisation mismatches on macOS.
- **Parse oh-my-pi fallback chains with `yaml.safe_load`.** `config_chains` in the oh-my-pi adapter
  replaces its hand-rolled indentation parser with `yaml.safe_load`, reading inline empty chains
  such as `[]`, returning an empty mapping on unparseable or deeply nested YAML (`yaml.YAMLError`,
  `ValueError`, `RecursionError`) or non-mapping documents and tables, and ignoring non-string
  keys, non-list chain values, and non-string chain entries.
- **Deduplicate version comparisons between `doctor` and `setup`.** `lib/harness/setup.py` reuses
  `numbers` and `meets` from `lib/harness/doctor.py`, whose `meets` now accepts both dotted version
  strings and integer tuples and returns `True` on an empty minimum list. `harness test --changed`
  maps edits of `lib/harness/doctor.py` to both `doctor:*` and `setup`.
- **Replace dynamic `exec(compile(...))` loads of `bin/harness` with `SourceFileLoader`.**
  `install.boot()`, `githooks/pre-commit-wiki`, and `.github/workflows/test.yml` load
  `bin/harness` through `importlib.machinery.SourceFileLoader` instead of `exec(compile(...))`,
  removing the `S102` lint suppression for `lib/harness/install.py` while keeping
  `githooks/pre-commit-wiki` within the closed Python 3.0 syntax subset.

- **Extract inline `selftest()` suites from `adapters/{claude,opencode,omp}/adapter.py` into
  `tests/adapters/{claude,opencode,omp}.py`.** `selftest()`, all adapter test helpers and test-only
  constants (`MOVED` in `claude`, `FIXTURES` in `opencode`), and test-only imports move out of the
  three adapters into `tests/adapters/{claude,opencode,omp}.py`, while keeping all
  `frontends.MEMBERS` and cross-module production helpers (`claude.rule_matches`,
  `settings_template`, `render_source`, `roots`, `copies`, `matcher_cases`; `opencode.render_plugin`;
  `omp.guard_paths`, `render_rule`, `KAIMON_TIMEOUT_MS`) intact with identical runtime behaviour.
  Each new suite loads its adapter through `frontends.adapter("<name>")` with strict `Protocol`
  typing, keeps the exact 51-part discovery list in `harness test`, and passes stripped `ruff check`
  and `basedpyright --baselinemode=discard` with zero `# noqa`, `# type: ignore`, or
  `cast("Any", ...)`. `lib/harness/install_cases.py`'s `setup_guard_cases()` now loads
  `layer_cases`, `install_cases`, and `omp_cases` from `tests/adapters/{claude,opencode,omp}.py` via
  `importlib.util.spec_from_file_location` cached under `harness_test_adapters_<name>`,
  `tests/harness/testrun.py` updates `_scratch_overlap_cases` to use a synthetic inline adapter
  and updates `_scratch_adapter_location_cases` and `_scratch_adapter_edge_cases` to match
  `adapters/opencode/adapter.py` no longer defining inline `selftest()`, and
  `docs/src/components/adapters.md` and `docs/src/harness-command.md` reflect that adapters keep
  their test cases in `tests/adapters/<frontend>.py`. `pyproject.toml` narrows
  `"adapters/*/adapter.py"` in `[tool.ruff.lint.per-file-ignores]` to
  `"adapters/{antigravity,omp,opencode}/adapter.py" = ["PLR2004"]` and shrinks
  `extend-per-file-ignores` for `adapters/claude/adapter.py` (20 -> 9),
  `adapters/opencode/adapter.py` (15 -> 8), `adapters/omp/adapter.py` (12 -> 7), and
  `lib/harness/install_cases.py` (9 -> 8); `.basedpyright/baseline.json` shrinks from 3,301 to
  2,761 errors (-540) with zero `tests/` entries and zero new entries.

- **Extract inline `selftest()` suites from the final six non-reserved `lib/harness/` modules into
  `tests/harness/`.** `selftest()`, test-only helpers, test-only constants, and test-only imports
  move out of `lib/harness/{docs,repos,skill_triggers,units,install,testrun}.py` into
  `tests/harness/{docs,repos,skill_triggers,units,install,testrun}.py` (`lib/harness/sweep.py`
  retains inline `selftest()` as the reserved built-in part), removing `sandbox_test_module()` and
  the test-only `install_cases` import from `lib/harness/install.py`, loading
  `tests/harness/sandbox.py`'s `install_file_cases` via `Protocol` in `tests/harness/install.py`,
  copying `tests/adapters/<frontend>.py` alongside `adapters/<frontend>/adapter.py` in
  `load_cases()` with a regression check for adapters whose `selftest()` lives externally, updating
  `_scratch_overlap_cases` in `tests/harness/testrun.py` to use a synthetic inline module instead of
  assuming `lib/harness/units.py` defines inline `selftest()`, and updating stale references in
  `lib/harness/cli.py`, `lib/harness/profile.py`, `tests/harness/sandbox.py`, and
  `docs/src/harness-command.md`. All 51 part names in `harness test` stay unchanged (`docs`,
  `repos`, `skill_triggers`, `units`, and `testrun` keep their exact case counts and `install` adds
  one case in `load_cases()`), every new `tests/harness/*.py` suite passes stripped `ruff check`
  and `basedpyright --baselinemode=discard` with zero `# noqa`, `# type: ignore`, or
  `cast("Any", ...)`, `pyproject.toml` removes `install`, `testrun`, and `units` from
  `per-file-ignores` and shrinks all six `extend-per-file-ignores` entries, and
  `.basedpyright/baseline.json` shrinks from 3,985 to 3,301 errors with zero `tests/` entries.

- **Extract inline `selftest()` suites from six `lib/harness/` modules and move `script_cases.py` to `tests/harness/`.**
  `selftest()`, test-only helpers, test-only constants, and test-only imports move out of
  `lib/harness/{githooks,providers,frontmatter,network,environment,dotfiles_kit}.py` into
  `tests/harness/{githooks,providers,frontmatter,network,environment,dotfiles_kit}.py` (dropping the
  `githooks_cases` import from `lib/harness/githooks.py`, moving `KEYED` and `keyed` out of
  `lib/harness/providers.py` with local equivalents in `tests/harness/sandbox.py`, and keeping
  `outside_syntax` and its syntax tables in `lib/harness/environment.py`), and the test-only module
  `lib/harness/script_cases.py` moves completely to `tests/harness/script_cases.py` (removing
  `"script_cases"` from `lib/harness/cli.py` `MODULE_NAMES`, updating `lib/harness/testrun.py`'s
  `cli.modules()` count from 35 to 34, and updating `docs/src/harness-command.md`,
  `docs/src/components/scripts.md`, `docs/src/development.md`, `lib/harness/sources.py`, and
  `lib/harness/githooks_cases.py`). All 51 part names and case counts in `harness test` stay
  unchanged, every new `tests/harness/*.py` suite passes strict `ruff` and `basedpyright` checks
  with zero `# noqa`, `# type: ignore`, or `cast("Any", ...)`, `pyproject.toml` removes
  `dotfiles_kit`, `environment`, `frontmatter`, `providers`, and `script_cases` from
  `per-file-ignores`, removes `lib/harness/dotfiles_kit.py` from `extend-per-file-ignores`, and
  shrinks four other `extend-per-file-ignores` entries (`environment.py`, `frontmatter.py`,
  `network.py`, and `providers.py`), and `.basedpyright/baseline.json` shrinks from 4,279 to 3,985
  errors (`lib/harness/environment.py` removed completely) with zero `tests/` entries.

- **Extract inline `selftest()` from `adapters/antigravity/adapter.py` into `tests/adapters/antigravity.py`.**
  `selftest()`, all Antigravity test functions and helpers, test-only constants (`FIXTURES`,
  `MCP_DEADLINE_S`, `SPECIAL`, `EXAMPLE_TIERS`, `ANTIGRAVITY_TABLE`, `ROUND5`), and test-only
  imports (`contextlib`, `importlib`, `io`, `subprocess`, `sys`, `tempfile`, `Callable`, `fsutil`,
  and inline `install_cases`/`tomllib` imports) move from `adapters/antigravity/adapter.py` into
  `tests/adapters/antigravity.py`, while `random` is removed from `adapters/antigravity/adapter.py`
  and replaced by a deterministic SplitMix64 `_Rng` helper using `hashlib` in
  `tests/adapters/antigravity.py`. `rule_matches` and every member of `frontends.MEMBERS` (`NAME`,
  `TEMPLATES`, `register`, `plan`, `RESTART`) stay in `adapters/antigravity/adapter.py` with
  identical runtime behaviour. `tests/adapters/antigravity.py` loads the adapter via
  `frontends.adapter("antigravity")`, keeps the `antigravity` part name and 51-part discovery list
  in `harness test`, and meets strict `ruff` and `basedpyright` checks without `# noqa`,
  `# type: ignore`, or `cast("Any", ...)`. `pyproject.toml` shrinks
  `adapters/antigravity/adapter.py` in `[tool.ruff.lint.extend-per-file-ignores]` from 15 codes to
  5 (`E501`, `FBT002`, `PLR0912`, `PTH112`, `PTH118`), and `.basedpyright/baseline.json` is
  regenerated with zero entries for `tests/adapters/antigravity.py` (removing 692 entries from
  `adapters/antigravity/adapter.py`, from 876 to 184).

- **`gate.jl` includes split sibling and verification mirrors when selecting units for named mutants.** `named_units` in `scripts/gate.jl` picks registered split sibling mirrors (`<dir>/<stem>_*.jl` with no matching file under `src/`) and verification mirrors (`verification/<stem>.jl`, `verification/<stem>_*.jl`) from `test/runtests.jl`, avoiding false survivors when a source file's tests are split across multiple files or paired with a `test/verification/` file.

- **Extract inline `GROUPS` and `selftest()` from `lib/harness/doctor.py` into `tests/harness/doctor.py`.**
  All doctor test groups (`minimum`, `linux`, `darwin`, `exit`, `process`), `GROUPS`, `selftest()`,
  test-only helpers (`Fixture`, `stub`, `stubs`, `manifest`, `opencode_documents`, the
  `opencode_agents` fixture builder — while `Doctor.opencode_agents` remains a production method in
  `lib/harness/doctor.py` — `below`, `*_cases`, `level_two`, `fix_problems`), test constants, and
  test-only imports (`json`, `shlex`, `fsutil`, `unittest.mock`, `Collection`, `TypedDict`,
  `Unpack`) move from `lib/harness/doctor.py` to `tests/harness/doctor.py` (with unused `Any`
  removed and `Result` switching from `namedtuple` to `typing.NamedTuple`), keeping every
  `doctor:<group>` part name and case count identical while still refusing bare `--part doctor`.
  `lib/harness/testrun.py` loads `tests/harness/doctor.py` via `importlib.util.spec_from_file_location`
  with `sys.modules` caching, validates that `GROUPS` maps non-empty strings to callables and
  `selftest` is callable, rejects inline `selftest` or `GROUPS` on `harness.doctor` alongside
  `tests/harness/doctor.py`, and maps `tests/harness/doctor.py` to `doctor:*` in `OWNERS`.
  `pyproject.toml` shrinks `lib/harness/doctor.py` in `[tool.ruff.lint.extend-per-file-ignores]`
  from 15 codes to 5 (`PLR0911`, `PTH112`, `PTH113`, `PTH116`, `RUF005`), and
  `.basedpyright/baseline.json` is regenerated with zero entries for `tests/harness/doctor.py`.

- **Extract inline `selftest()` suites from `setup`, `sandbox`, `jobsandbox`, and `profile` into `tests/harness/`.**
  Inline `selftest()` functions, test-only helpers, test-only constants, and test-only imports are
  moved out of `lib/harness/setup.py`, `lib/harness/sandbox.py`, `lib/harness/jobsandbox.py`, and
  `lib/harness/profile.py` into `tests/harness/{setup,sandbox,jobsandbox,profile}.py`, preserving
  every part name and test case in `harness test`. `lib/harness/sandbox.py` drops its test-only
  `install_cases`, `fsutil`, and `jsonio` imports, `lib/harness/install.py` loads
  `install_file_cases` from `tests/harness/sandbox.py`, `lib/harness/testrun.py` switches its
  inline/external overlap check from `profile` to `units`, and `pyproject.toml` shrinks
  `lib/harness/profile.py` in `[tool.ruff.lint.extend-per-file-ignores]` to `["E741", "RUF005"]`.

- **Extract inline `selftest()` suites from 12 `lib/harness/` modules into `tests/harness/`.**
  Inline `selftest()` functions, test-only helpers, and test-only imports are moved out of the 12
  already-strict modules (`wikilint`, `changelog`, `protection`, `worktree`, `mutate`, `ownedjson`,
  `strict`, `autocommit`, `forge`, `update`, `fsutil`, and `fmt`) into matching external suites
  under `tests/harness/<name>.py`, preserving every part name and test case in `harness test`.
  Moving the test helpers removes the `install_cases` and `fsutil` imports from
  `lib/harness/forge.py` and test-only imports (`strict`, `environment`, `install`, `unittest.mock`)
  from the remaining production modules, and `pyproject.toml` drops the orphaned ruff
  `per-file-ignores` entries (`changelog`, `protection`, `strict`, `update`) and
  `extend-per-file-ignores` entries (`lib/harness/changelog.py`, `lib/harness/protection.py`).

- **Split the edge catalogue into an 8 KiB index, per-kind checklists, and searchable evidence files.** `skills/build-part/edges.md` keeps the head rules, the four universal numeric entries, and a `## Kinds of part` index table mapping all eight kinds of part to paired files under `skills/build-part/edges/`: concise `[XX-NN]` checklists capped at 8,192 UTF-8 bytes and uncapped `*-evidence.md` files preserving all 444 entries verbatim with matching `**[XX-NN]**` IDs. `lib/harness/script_cases.py` enforces the 8,192-byte UTF-8 cap, complete pairing with no orphans, and 1-to-1 ID parity in `harness test`, and the loop skills, agent definitions, Claude fixture, docs, and figure pins point to the split layout.

- **Allow own-repository `git merge`, plain `git apply`, and `git -C ... cherry-pick` without
  approval prompts.** Remove the 11 static `ask` rules for `git merge --abort`, `git -C * merge ...`,
  and `git -C * cherry-pick *` from `settings/settings.proposal.json` and
  `adapters/opencode/opencode.jsonc`, and enforce repository, branch, and option safety in
  `hooks/guard/git_writes.py`, `hooks/guard/rm_scope.py`, and `hooks/guard/sandbox_lift.py`.
  Plain single-call `git [-C <dir>]` commands now run without prompts for `cherry-pick` and plain
  `apply` in worktrees and own-organisation checkouts, and for `merge` in worktrees, on non-default
  branches of own-organisation checkouts whose `refs/remotes/origin/HEAD` is readable, or for
  `--abort` alone or allowlisted `--ff-only` / `--no-edit` merges (`SAFE_MERGE_FLAGS`) in
  own-organisation checkouts. Inherited `GIT_DIR`, `GIT_WORK_TREE`, or `GIT_COMMON_DIR` environment
  variables ask on `cherry-pick`, `merge`, and `apply` (while missing `cwd` on a relative
  `git merge` still denies first in `rm_scope`). Foreign repositories outside worktrees,
  default-branch, detached-HEAD, or unknown-`origin/HEAD` non-plain merges outside worktrees, all
  `git am` invocations, and `git apply` with `--index`, `-3`/`--3way`, `--directory`,
  `--unsafe-paths`, `--build-fake-ancestor`, or `--exec` (including abbreviations and arguments past
  `--`) still ask. Antigravity's lift check lifts safe plain `git apply` options before `--` out of
  its sandbox while keeping `git am` and `--index`/`-3`/`--3way`/`--directory`/unsafe `apply`
  options before `--` inside (where `git_kept` denies them); option-shaped arguments after a literal
  `--` (such as `git apply -- --index`, where Git reads `--index` as a patch filename) are lifted by
  `sandbox_lift.py` and asked by `git_writes.py`, so Antigravity prompts rather than denies through
  `git_kept`. Standalone `patch` remains unallowed.

- **Remove `scripts/hostile.jl` and `scripts/hostile-test.jl` after the blind 20-PR trial declined
  adoption.** The replay across 20 merged Julia pull requests caught 0 of 34 serious edge-input
  findings (against the 40 % adoption threshold) while emitting 27–28 false-alarm `FAIL:` lines
  (3–4 distinct root causes). Removes the script, its test file, its `.github/workflows/julia.yml`
  matrix entry, and its `docs/src/components/scripts.md` section.

- **Add lazy CLI subcommand dispatch, external `tests/` discovery in `harness test`, and
  test-free `jsonio.py` modules.** `lib/harness/cli.py` dispatches known top-level subcommands
  through a lazy table (`SUBCOMMANDS`) so invocations such as `harness get home` import only their
  owning module instead of loading all 31 modules in `cli.MODULES` and all four frontend adapters,
  while preserving `cli.modules()`, `--help`, `strict.py` mocks, and broken-adapter exit 2 on paths
  that load adapters (`--help`, fallback registration, adapter subcommands, and `install`).
  `lib/harness/frontends.py` moves single-adapter loading into `adapter(name)` so adapter
  subcommands and `--part <adapter>` load only the requested adapter, and accepts external adapter
  suites in `tests/adapters/<frontend>.py` while enforcing exactly one `selftest` location (inline
  or external). `lib/harness/forge.py` defers its `install_cases` import to its test helper so
  `harness.forge` cold-imports without a circular import. `lib/harness/testrun.py` discovers
  external `selftest()` suites under `tests/harness/`, `tests/adapters/`, and
  `tests/guard/test_*.py` (`guard:<name>`), loads `--part` targets lazily, rejects duplicate
  external part names and inline/external or built-in `sweep` collisions, and maps `tests/` paths
  and `hooks/guard/jsonio.py` in `OWNERS`. Inline `selftest()` code is removed from both
  `lib/harness/jsonio.py` and `hooks/guard/jsonio.py` (which stay stdlib-only and byte-for-byte
  identical) and moved to `tests/harness/jsonio.py` and `tests/guard/test_jsonio.py`, with `tests/`
  checked under strict `ruff` and `basedpyright`.

- **Upgrade the pinned `srt` sandbox runtime to `0.0.84` and add Dependabot tracking for the
  harness.** `sandbox/srt/package.json` and `sandbox/srt/package-lock.json` pin
  `@anthropic-ai/sandbox-runtime` `0.0.84` (keeping the `node-forge` `1.4.1` override and Node.js
  `22.12` minimum), so `harness setup` installs `0.0.84` with its upstream HTTP proxy and SOCKS
  MITM security fixes; `harness test setup` checks the `0.0.84` version and lockfile integrity, and
  the setup and dependency docs reflect `0.0.84`. `.github/dependabot.yml` tracks weekly updates
  for `npm` (`/sandbox/srt` and `/docs`), `uv` (`/`), `github-actions` (`/`), and `julia` (`/`
  ignoring the pinned `Aqua` dependency).

- **Fix definite guard hook bugs across lone surrogates, brace and parenthesis bounds, cross-case
  bracket ranges, `rm_scope` precedence, redirection targets, subcommand slicing, multi-push
  inspection, and here-strings.** `hooks/guard/frontends/claude.py` catches `UnicodeEncodeError`
  on lone UTF-16 surrogates in Bash commands and raises `HarnessError`, `hooks/guard/shell.py`
  rejects `0xD800..0xDFFF` in `code_point()`, and `hooks/guard/paths.py` catches
  `UnicodeEncodeError` across its OS lookups. `hooks/guard/path_list.py` bounds brace width before
  integer parsing in `starred()`, `group_globs()`, and `sequence()`, replaces recursion in
  `segments()` with a size-bounded explicit stack that fails closed in `ruled()`, and expands
  bracket character ranges in original code-point order before case-folding across ASCII and
  Unicode in `overlaps()`, `glob_automaton()`, and `glob_steps()` (handling non-1-to-1 `U+0130`
  and `U+03A3` folds and failing closed on negated brackets).
  `hooks/guard/rm_scope.py` records `git rm` and `git merge` `ask` verdicts into `unknown` so a
  later `rm -rf` `deny` wins. `hooks/guard/sandbox_semantics.py` skips redirection targets in
  `parts()` and slices subcommand arguments by index via `git_subcommand_at()` in
  `path_screened()` and `in_work_tree()`. `hooks/guard/git_writes.py` inspects every `push` write
  in a part in `push_refusal()` (skipping `git` tokens inside an earlier `git` call's global
  option header in `writes()` and inside an earlier push's option span in `push_refusal()`,
  checking the full tail on the first push, caching default branches per repository, and parsing
  positional arguments once per check to stay linear) and consumes `--config-env`'s argument in
  `repository_of()`. `hooks/guard/shell.py` ignores `<<<` here-strings when computing the heredoc
  scan boundary in `cut_heredocs()`.

- **Fix eight core library, CLI bootstrap, and worktree hook defects.** `harness repos push` runs
  `git push --porcelain` without a 60 s cutoff, resolves Git's configured push remote instead of
  hardcoding `origin`, parses the destination ref(s) reported by `--porcelain`, and verifies every
  matched destination ref against non-empty `HEAD` via `git ls-remote` (requiring exit status 0 and
  no rejected or deleted status). Non-Claude `[setup]` profiles skip loading `[claude]`
  models when `models.toml` omits `[claude]` (while still validating neutral frontmatter), and
  `harness worktree` falls back to the checkout's `hooks/worktree.py` when a non-Claude frontend
  is installed without `~/.claude/hooks/worktree.py`. `harness update` invokes
  `repo / "bin" / "harness"` with `RESEARCH_HARNESS_INTERPRETER` cleared, and `bin/harness` checks
  the `.harness-sync` stamp against `uv.lock` (preserving `dev` stamps and unstamped `dev`
  environments when re-syncing outside a session). `network.registrable` matches multi-label
  suffixes only at label boundaries, and `network.check_entry` rejects single-label hosts in
  `allow`, `fetch`, and `infrastructure` and non-ASCII port digits. `protection._workflow_triggers`
  reads both unquoted `on` (`True`) and quoted `"on"` keys. Antigravity's `worktree_rule` embeds
  `install.python_interpreter()` when `RESEARCH_HARNESS_PYTHON` is set. `hooks/worktree.py` refuses
  empty or whitespace-only `worktree_path` values before resolving paths and treats unreadable
  `.git` files in `record_of` as `orphan` rather than aborting sweeps. `hooks/worktree_manifest.py`
  computes `=X.Y` and `=X` compat bounds as single-version ranges (`bump(v, PATCH)`), verifies
  manifest string UUIDs case-insensitively against `Project.toml` `[deps]`, and warns cleanly on
  malformed TOML field types.

- **Julia git hooks and scripts handle multi-byte UTF-8 text, non-ASCII filenames, experiment
  repositories, custom test groups, rename diffs, and ISO-8601 timestamps reliably.** Error
  truncation in `explicit-imports.jl` and `format-tree.jl` uses character-safe `first(..., N)`
  so multi-byte UTF-8 characters do not raise `StringIndexError`, and `format-tree.jl` calls
  `JuliaFormatter.format` once per file in report-only mode. Git listings and diffs in
  `run-tests.jl`, `format-tree.jl`, `nfc.jl`, `mutants.jl`, and `pre-commit.jl` pass
  `-c core.quotePath=false` to disable octal escaping of non-ASCII filenames. `run-tests.jl`
  `state_code` emits `"began"` and skips only the package-load callback when `Project.toml` lacks
  `uuid` or `name`, and `mutate.jl --warm` resolves a leading `full` unit as the full suite and
  other units with custom groups from `test/ci-groups.toml` via `RunTests.group_names(pkg)`.
  `pre-commit.jl` `added_lines` pins `diff.noprefix=false`, `diff.mnemonicPrefix=false`,
  `--src-prefix=a/`, and `--dst-prefix=b/`, decodes C-quoted `+++ "b/..."` path headers, and
  filters `@@` hunks by `diff --git` / `+++` headers before hunk bodies. `transcripts.jl`
  `minutes` parses whole-second and fractional-second ISO-8601 timestamps (including lowercase `z`
  and hour-only or hour-minute offsets) without fixed byte slicing, and `instructions.jl`
  `runs_tsv` filters rows by the half-open `[from, to)` window using parsed UTC timestamps in
  `inwindow`.

- **Fix eight edge-case defects across shell shims, scripts, workflows, and the dotfiles absorb
  helper.**
  `sandbox/shims/ps` rejects `0` and all-zero digit strings via `refuse()` (exit 2) instead of
  signalling the process group with `kill -0 0`. `adapters/claude/statusline-command.sh` reads its
  seven `jq` fields one per line via `IFS= read -r` (sanitising embedded newlines) and pins
  `LC_ALL=C` so empty rate limits never shift later fields and fractional percentages and token
  counts format consistently under non-C locales. `launchagents/claude-autocommit` refuses `"C"`
  copy porcelain records alongside `"R"` rename records so source paths are never misparsed as
  separate status entries. `githooks/workflows/Downgrade.yml` and `githooks/workflows/CI.yml` keep
  their `groups` jobs in parity by emitting `[{"group": ..., "args": ...}]` matrix rows so
  `Downgrade.yml` passes explicit group names in `test_args` when `split = false` rather than empty
  arguments. `scripts/audit/crosscheck.sh` guards the final `printf` on `${#failed[@]} -gt 0` so
  macOS `/bin/bash` 3.2 under `set -u` exits 0 when no file failed. `scripts/parts-table.awk`
  parses `## Parts` and `### File collisions` rows and separator lines both with and without a
  trailing `|`. `scripts/session-tokens.py` exits 0 on empty project trees and zero
  call/cost/carried totals (reporting `0.0%` share when `total_carried` is zero) and checks
  `"subagents"` in path components relative to `~/.claude/projects` instead of substring matching.
  `examples/dotfiles/dot_local/bin/executable_dotfiles-absorb.tmpl` fails
  `unchanged_in_source` on failed `chezmoi`/`sha256` pipelines or an empty `written` hash so empty
  outputs never compare equal as unchanged.

- **Add `scripts/hostile.jl` and `scripts/hostile-test.jl` to run base and head side by side on
  hostile numeric inputs.** The runner evaluates a case file in isolated base and head test
  environments across `Float32`, `Float64`, `BigFloat`, `Int`, and `ForwardDiff.Dual` (when
  `ForwardDiff` is loadable in the test environment) and across each case's scale range endpoints
  and `1.0` when inside that range. It fails on non-finite results from finite inputs, wrong
  numeric element types (exempting `Bool` and `AbstractArray{Bool}`), or errors on head where base
  returned a value, and reports other base-head differences beyond `8 * eps(real(T))` as `INFO:`
  for review.

- **Require full `refs/heads/<branch>` destinations for explicit `git push --no-verify` refspecs.** Rejecting shorthand destinations prevents Git from resolving an explicit push target to a different remote ref than the guard inspects.

- **Parse `git push` options sequentially across all push guards.** Shared option-width parsing prevents values of options like `-o` from hiding subsequent deletion refspecs or `--no-verify` flags.

<!-- coderabbit-ai-generated:v1 -->

- **Antigravity's URL guard honors WebFetch host denials.** A new deny takes effect after reinstall even if the desktop keeps an earlier grant for that host.

- **Validate registered worktree paths before allowing forced removal.** Forced `git worktree remove` now requires the operand to resolve unambiguously to a single registered linked worktree below `~/Research/.worktrees/`.

- **Replace the GraphQL string regex with a linear-time scanner.** The `gh api` GraphQL write guard now handles escaped block-string delimiters without catastrophic backtracking and asks for approval on unterminated strings.

- **Protect both requested and resolved paths in the edit-scope hook.** Symlinks into or across worktree boundaries can no longer bypass approval for hooks and workflows or share session grants across different worktrees.

- **Check index flags before allowing forced worktree removal.** Forced `git worktree remove` now asks for approval when the worktree index holds `assume-unchanged` or `skip-worktree` entries that can hide changes to tracked files.

<!-- coderabbit-ai-generated:v1 -->

- **Protect custom OpenCode installations from session writes.** The generated sandbox policies make the OpenCode configuration directory read-only. Run `harness install --apply` with the same `OPENCODE_CONFIG_DIR` used to launch `agentbox opencode`; choose a dedicated directory for OpenCode's configuration.

- **Reject symlinks in Claude install sources.** The Claude adapter now opens instruction and bundle source paths component by component with `O_NOFOLLOW` and descriptor-pinned reads, so symlinked or concurrently renamed source directories cannot divert installed files.

- **Quote model and effort values in OpenCode agent frontmatter.** `adapters/opencode/adapter.py`
  now serializes `model`, `variant`, and `reasoningEffort` values with single-line double-quoted
  YAML strings via `yaml.safe_dump`, preventing multiline or YAML-syntax values in model tables
  from injecting extra frontmatter keys.

- **Escape control characters in Claude permission reports.** The `settings surface` and `settings compare` commands display transcript text safely while preserving prompt counts.

- **Bound nested `runtests.jl` scanning in `scripts/test-layout.jl`.** `layout` now tracks
  canonical `realpath` runner paths to detect cyclic nested `runtests.jl` includes, scan shared or
  symlinked runners only once, and enforce limits of 128 runner files and 4 MiB of total runner
  source bytes. When a cycle or limit triggers, `layout` returns a `scan_error` that
  `violations`, `order_violations`, and `githooks/verify-workflows.jl` report under `[D2]` without
  printing grouped checks, and `scripts/test-census.jl` marks the repository as `(scan incomplete)`.

- **Deny reads of provider key files across Linux sandbox profiles.** Emit `credentials.files` deny entries for `{file:}` provider keys in every generated Linux `srt` profile and reject expanded Linux key paths containing glob characters.

- **Restrict absolute `gh api` endpoints in `scripts/gh-token.py`.** Require HTTPS on `github.com`, `api.github.com`, or `uploads.github.com` at port 443 with no URL credentials before reading tokens or starting `gh`.

- **Pin `harness update` to the reviewed `refs/remotes/origin/main` commit.** Resolve the exact commit SHA once after fetching and use that SHA for diff review, confirmation, and `git merge --ff-only`.

- **Disable Git hooks during `scripts/probe-agentbox.py` setup.** Pass `-c core.hooksPath=/dev/null` to setup `git` calls and configure `core.hooksPath` to `/dev/null` instead of a writable directory in the probe tree.

- **Pin writable ancestors of protected paths in Linux `sandbox/jobbox`.** Bind writable parent directories of static write denies and discovered Git paths onto themselves so a confined job cannot relocate protected paths by renaming an ancestor.

- **Reject path traversal characters in council seat names.** Require every council seat name in `models.toml` to be a single filename component without `/`, `\`, NUL, `.`, or `..`.

- **Enforce Linux job-sandbox write denies on nested directory and file grants.** Keep writable grants that lie inside a `deny_write` path read-only instead of dropping the write deny, while still allowing explicit `allow_write_files` exceptions.

- **Bound YAML alias expansion and depth in `harness wikilint`.** Refuse cyclic YAML aliases, excessive nesting depth, and documents that exceed the expanded-node work budget before exposing frontmatter data.

- **Reject overlapping writable bind aliases in `sandbox/jobbox`.** Refuse Linux bind sources whose resolved paths overlap under different sandbox mappings when either bind is writable, while preserving aligned overlays and pins.

- **Validate token counts and totals in `scripts/audit/crosscheck.sh`.** Reject non-integer or out-of-range jq token values and guard shell arithmetic totals against overflow.

<!-- coderabbit-ai-generated:v1 -->

- **The GitHub CLI wrapper clears inherited Enterprise tokens when it runs without a token.** Commands that the wrapper treats as anonymous no longer authenticate with an inherited GitHub Enterprise Server token.

<!-- coderabbit-ai-generated:v1 -->

- **Keep protected Git metadata in place under the macOS job sandbox.** Directory moves and removals under `~/Research` require an unconfined process.

<!-- coderabbit-ai-generated:v1 -->

- **Bound workflow matrix expansion in `harness ci-protection`.** The command rejects matrices that exceed GitHub's 256 row limit or exhaust the work budget shared by a repository's extra workflows. It reports the workflow and job instead of exhausting local resources.

- **Nine conflicting instruction passages now hold one rule.** `rules/julia-docs.md` leaves the
  docs build of `julia-builder` to the pull request's Documentation workflow while other sessions
  run it; `rules/julia-code.md` scopes abstract-field fixes to the structs that the change touches
  and lists the others in the report; `skills/julia-surgical-fix/SKILL.md` scopes its limits and
  `git switch` ban to fixing a finding so an agent with a part or branch follows its own
  definition; `skills/julia-performance/SKILL.md` bars comparing two `@allocated` readings with
  `==` while permitting a minimum of warm readings to be compared with 0;
  `skills/julia-release/SKILL.md` marks `git reset --hard origin/master` as a user command;
  `skills/build-part/SKILL.md` sets `model: large` and removes the sonnet dispatcher paragraph;
  `agents/julia-pr-shepherd.md` and `adapters/claude/CLAUDE.md` align on `cacheTtl: 1h` while the
  shepherd still waits for no CI run; `hooks/context-handoff.py` directs a dispatching session to
  start a new session without asking and a single-task session to finish in place; and
  `adapters/antigravity/UNDER-ANTIGRAVITY.md` adds a `git` section injected by
  `adapters/antigravity/adapter.py` into every agent with the `shell` tool.
- **Suite coverage for the unified rules and hand-off text.** `lib/harness/script_cases.py` adds
  `one_rule(read)` and its controls, `hooks/probe.py` checks the full hand-off text of
  `context-handoff.py`, and `adapters/antigravity/adapter.py` tests the `git` section and updates
  its fixtures (`julia-builder`, `julia-critic` and `reader`).

- **Detect shell function redefinitions of directory builtins.** The shell guard now tracks function definitions shadowing `cd`, `pushd`, `popd`, `exit`, and `builtin` so redefined builtins cannot establish false working directory guarantees.

- **Confine worktree sweep and direct removal Git operations in `srt`.** `hooks/worktree.py` runs sweep and direct removal Git commands under a private no-network cleanup profile and stages worktrees for non-forced removal.

- **Isolate Linux job sandbox devices.** `harness render` replaces `--dev-bind /dev /dev` with a private `/dev` (`--dev /dev`) and binds only detected CUDA and ROCm compute character devices for Kaimon.

- **Pin worktree root and staging directories by file descriptor.** `hooks/worktree.py` opens the worktree root and staging directories with `O_NOFOLLOW` and checks directory inode identity across moves, repairs, and removals.

- **Keep the worktree broker responsive to authenticated requests.** Limit how long incomplete requests can stay open, and check request tokens before handing work to the serial Git worker.

- **Keep hook and workflow installation inside the selected checkout.** The installers refuse symbolic links in destination paths so that copying files, setting execute permissions and removing retired workflows cannot be redirected through them.

- **Give each formatter run its own diagnostics directory.** The formatter keeps its log and retry files open so that existing paths cannot redirect writes. It prints the new log path under the configured output directory.

- **Keep changelog rollups inside the fragment directory.** The CLI rejects a symlink in place of `changelog.d/` and reads and removes fragments through the directory it originally opened.

- **Reject symlinks during changelog rollup.** The rollup reads regular fragments from the repository’s `changelog.d/` and refuses linked fragments or a linked fragment directory before their contents can enter the changelog.

- **Reject redirected Git metadata in linked worktrees.** The sweep and removal hook keep worktrees whose admin path or backlinks use symlinks, so Git cannot read a different repository's configuration through those links.

- **Changelog rollups safely update regular files.** The changelog command rejects symbolic links and other nonregular outputs, and replaces the changelog atomically before deleting fragments.

- **Prompt when nested shell scripts exceed the inspection depth limit.** The shell guard now tracks when nested `sh -c`, `eval`, or `trap` scripts reach the depth cap and prompts for review in `rm_scope` rather than passing unread scripts.

- **Verify heredoc boundaries before stripping them in the shell guard.** `cut_heredocs` now tracks quotes, comments, escapes, and here-strings, leaving uncertain heredocs unstripped and prompting in `rm_scope` when removal commands cannot be safely parsed.

- **Extract `eval` and `trap` scripts across redirections.** The shell guard now skips redirections and their targets when reading `eval` and `trap` arguments, preserves outer redirections, keeps quoted numeric arguments, and does not treat redirection targets as builtins.

- **Inspect split strings in clustered `env` options.** The shell guard now reads the command supplied by `-S` when that option follows another short flag in the same cluster.

- **Restrict Antigravity's Git sandbox lift to approved subcommands and options.** `sandbox_lift` now allowlists all Git subcommands permitted by Claude Code's rules and safe options, while refusing executable-selecting options such as `--upload-pack`, `--extcmd`, `--exec`, `--textconv`, `--template`, and config-editing flags.

- **Disable `core.fsmonitor` in `git check-ignore` probes.** The shell file-write guard passes `-c core.fsmonitor=false` to `git check-ignore` so repository config cannot spawn an fsmonitor helper during preflight checks.

- **Compare the destination tree in `git push --no-verify` checks.** The maintenance-push guard now checks `git diff-tree` from the destination's remote-tracking ref to the pushed tip, so an `-s ours` or combined merge cannot hide source changes.

- **Harden `git push --no-verify` target detection.** The maintenance-push guard now refuses abbreviated bulk options (`--tag`, `--follow-tag`), `--repo` overrides, `remote.*.mirror`, and `push.followTags`.

- **Parse quoted startup `source` targets with the shell lexer.** `startup_dots` now lexes the full argument after `source` or `.` so quoted paths containing spaces are read rather than truncated.

- **Widen directory state across loops that change directories in `rm_scope`.** Loops containing `cd`, `pushd`, or `popd` now widen the possible working directory and clear the saved directory stack at loop entry and exit.

- **`dispatch-delta.jl` fails on public names that a branch leaves without a docstring.** Each side
  records whether each public name of the package's module tree is undocumented by
  `Docs.undocumented_names` and its defining module by `Base.binding_module`, so new undocumented
  public names, new undocumented public submodules and public names that lose their docstring fail
  as `FAIL: new undocumented public name: <module.>name`. Old undocumented names at the same public
  path and re-exported names of other packages pass, and a binding public at two paths reports once
  under its shorter path.
- **`dispatch-delta.jl` reports uses of removed names in tests, docs, scripts, examples, benchmarks,
  extensions and `README.md`.** Names defined by the package or its loaded extensions on the base
  that no module of the package binds on the head (at least four characters by `length` and not
  operators) are searched as whole words in `.jl` files and in Markdown code spans and fenced code
  blocks, skipping `docs/build/`, `CHANGELOG.md`, `changelog.d/` and `KNOWN_ISSUES.md`, and
  reported as `INFO: gone name still used: <name> at <file>:<line>`. `--api` prints neither new
  line.

- **Resolve symlinks in filesystem order and ask on uncertain globs in `rm_scope`.** Recursive `rm` operands now follow ancestor symlinks before processing `..`, preserve a final symlink unless trailed by `/` or `/.`, and ask on multi-segment or non-simple glob patterns.

- **Bound glob matching time in the path guard.** Multi-wildcard globs now use linear-time run matching instead of backtracking regular expressions in `segment_glob` and `name_pattern`.

- **Deny unparseable shell commands that may contain a `gh` or `glab` API call.** When shell parsing fails on a command mentioning `gh` or `glab`, the API write guard now fails closed instead of passing.

- **Enforce `gh` and `glab` API write guards when flags precede `api`.** The API guard now follows Cobra subcommand parsing so leading flags such as `-X DELETE` or `--method` cannot bypass write or deletion checks.

- **Guard relative GraphQL request files against `env` working directory changes.** The GitHub API guard now asks when an `env` option can change the directory from which `gh` reads a relative `-F query=@<file>` or `--input <file>` path.

- **Antigravity protects the files it actually uses when the profile home differs from the process home.** The guard and native grants cover the actual Kaimon token and MCP configuration, and the guard protects the installed instructions and agent definitions at their real destinations.

- **Skip a leading `--` when parsing `eval` scripts in the shell guard.** `eval_script` strips Bash's option terminator before joining the remaining words, so `eval -- 'rm -rf …'` is classified under the real command.

- **Guard against Git aliases loaded through inline config includes.** The Git write guard now treats `-c` and `--config-env` `include.path` and `includeIf.*` options as potentially defining aliases, so included aliases cannot bypass default-branch push refusals.

- **Reject in-checkout ast-grep configurations for native parser loading.** The pre-commit hook and static gate now resolve `sgconfig.yml` only from `RESEARCH_HARNESS_AST_GREP_CONFIG` or parent directories strictly above the repository root, refusing configurations and symlink targets inside the checkout.

- **Apply shell guards to commands wrapped by `time`.** GNU and macOS timing options no longer hide the command from the recursive removal check. The check asks when it cannot read the timing options and the command mentions a removal.

- **Fix GraphQL comment handling in the GitHub API guard.** Carriage returns end comments, so subsequent operations are still checked against the approval policy.

- **Ask before combining GraphQL request files with shell output redirection.** The guard now asks when a shell redirection could change the request file before GitHub CLI reads it.

- **Check every file in shell editors' scratch exception.** The guard refuses mixed scratch and non-scratch in-place edits and recognizes clustered editor flags in oh-my-pi and OpenCode.

- **The archive guard refuses shell commands it cannot read when they may contain a Git archive call.** An open quote on a later line no longer lets the command skip the archive output check.

- **Protect the oh-my-pi guard in custom installations.** The guard and outer sandbox deny writes to enforcement files in the selected agent directory. Reinstall using the same `PI_CODING_AGENT_DIR` used to launch oh-my-pi, then restart the session.

- **OpenCode's generated configuration is private.** Install writes it with mode 0600 because native provider options can contain credentials, and repairs the mode on existing copies.

- **Guard all reachable paths when `find` cannot safely narrow its selection.** Only a pure conjunction of static name or path predicates (with implicit printing or a trailing `-print`/`-print0`) narrows the check; negated, branched, action-bearing, or unfiltered `find` expressions and `-files0-from` now check every reachable path.

- **Ask before recursive removal when an earlier command may change a zone path.** The removal guard now prompts when an earlier non-read-only command or command substitution in the same shell call could create or replace an ancestor before `rm -rf` runs.

- **Honor the rightmost `--glob` or `--regex` flag when checking `fd` paths.** The shell path guard now evaluates `fd` matching-mode flags in order so a later `--regex` overrides an earlier `-g` or `--glob`.

- **Enforce path restrictions on both symbolic link names and resolved targets.** The path guard now resolves concrete paths, shell operands, glob matches, and program search matches so a permitted link alias cannot bypass a deny rule.

- **Guard unfiltered recursive `rg` and `grep` searches against denied paths.** Recursive searches without a positive inclusion filter now check every reachable path below their search roots instead of skipping the program-level path check.

- **The shell path guard checks literal tilde directories in the working directory.** A quoted
  or escaped tilde in an assignment stays literal when the variable is used in a glob, so the
  guard checks the same directory as the shell.

- **Track the working directory after `popd -n`.** The recursive removal guard now checks relative paths from the directory where the shell stays. If directory stack options make that directory uncertain, the guard asks before a relative recursive removal.

- **Worktree creation leaves existing Julia manifests and symbolic links untouched.** The broker seeds compatible manifests inside its sandbox before moving the worktree into place.

- **The shell path guard accounts for ANSI-C quoting when checking glob context.** It checks
  relative globs in the directories selected by decoded shell commands and includes hidden names
  when decoded shell options enable them.

- **`gate.jl` runs the static checks of a branch, so they fail before the pull request opens.** The new
  step `static` runs the stages `changelog` and `tense` of `check.jl`, which blocked only in CI, and
  the ast-grep rules, which ran only at a commit. A hit of severity `error` on a line that the
  branch adds fails the step. Where ast-grep gives no verdict, the step gives none, and a missing
  `ast-grep` is no pass.
- **`gate.jl` runs the doctests.** Its header said that the step `tests` ran them, and no step did. The
  new step `doctests` runs the group where the branch changes `src/`, `ext/`, `docs/` or `README.md`.
- **`gate.jl` runs its cheap steps first, and `--quick` runs only those**: `static`, `format`,
  `dispatch` and `doctests`. `--quick` takes no `--named` list.
- **`build-part` runs the quick gate before the critics of each round of a Julia part.** A failed step
  goes back to the builder that reported last, no critic starts, and the round does not count.
- **The step `format` of `gate.jl` reads the file list of CI**: the `.jl` files of `<base>...HEAD`, with
  a renamed file under its new path. A file that a branch renamed and edited was not checked.
- **The step `format` of `gate.jl` fails for a `.jl` file that does not parse**, as the stage of CI
  does, and names the file and the error. Such a file passed the step.

- **In a test round, a defect that the branch causes waits for the next PASS.** The rule holds for a
  reproduced defect in code that a critic lists without blocking on it, also outside every clause.
  At that PASS the defect takes the route that `build-part` gives to such a defect of a passing
  critic, so it does not become a follow-up issue only because the round writes tests.
- **`part-critic` gives each blocking defect a cause**, from the list of `julia-critic` and
  `python-critic`. The dispatcher of `build-part` reads it to choose the next step.
- **`build-part` lists the open issues for a spec bundle with a command that the guard accepts.** The
  command redirected the output of `gh`, which then ran in the sandbox without its token. `harness
  test` fails on each line with a `gh` or `glab` command in the `bash` blocks of `agents/`,
  `skills/` and `instructions/` that the guard refuses for this reason.
- **`harness test` ties the two routes for wrong code in a test round to their conditions**, and
  reports the loss of the case of a second FAIL in a row that only lacks evidence, and of the stop
  after the round that follows a test round.
- **The example plan of the documentation states the range of its numerical clause.**
- **The edge catalogue gains two entries on rule text**: one rule that several passages state, and a
  phrase check that leaves out the condition or the verb.

- **A critic round that fails only for lack of evidence gets a test round, not the arbitrator.** When
  every blocking defect has the cause `evidence`, `build-part` spawns a builder that writes tests and
  changes no code outside the tests. Such a FAIL does not count towards the second FAIL, `blocked` or
  the end of the second loop of a `fresh build`. A second one in a row goes to the arbitrator, and so
  does a test that shows wrong code after a verify round. A named mutant that survives in the gate
  or in a row of a critic's *Left for the dispatcher* counts as `evidence`.
- **`build-part` fixes a reproduced defect that a passing critic lists before the finish.** The
  defect gets a fix round and a verify round when it gives a wrong result inside the range of a
  clause and the branch causes it. The rule holds at every PASS. A FAIL on such a fix stops the loop
  after a ruling, and counts towards the second FAIL otherwise; a FAIL that only lacks evidence gets
  its test round first. A defect in code that the critic did not reproduce, that the branch does not
  cause, or that lies at a magnitude outside the range that a clause states becomes a follow-up
  issue. Every other reproduced defect in code or in a test that the branch causes still goes to the
  arbitrator, through the question of the finish builder.
- **The `arbitrator` narrows a numerical range itself.** It does so where the failing case overflows,
  underflows or is subnormal, neither the part nor its plan names an application that reaches a
  magnitude that the new range leaves out, and the behaviour on `NaN` and `Inf` stays. The decision
  names the old and the new range, and the pull request lists it. Every other narrower clause still
  waits for the user.
- **A numerical clause states the range of magnitudes at which it holds.** `plan-parts` asks for it,
  and the edge catalogue, the *Hostile inputs* of `evidence.md` and the probes of the `advisor` and
  the `arbitrator` stay inside it. Where a clause states no range, a critic probes at ordinary
  magnitudes and at `1e±8`.

- **A part of `build-part` waits for the user when the CI run of its pull request does not start.** A
  job that runs only on a pull request is skipped in a manual run, so the round had no way to end.
  When no run has started 10 minutes after the push, the state cell names the missing jobs, and the
  skill goes on with the next part. A part of `build-reviewed` has no pull request before its finish,
  so such a job waits for the finish there. When a CI job fails on that pull request, the skill starts
  one fix round; a job that fails after it goes to the user.
- **The arbitrator gets the head and the output of a gate or a CI job that fails after a PASS.** Its
  inputs named only the heads of the critic rounds and the failures of the suite.
- **`build-reviewed` runs the pull-request command that a finish builder of Antigravity or oh-my-pi
  returns**, by step 7 of `build-part`, and writes the result of the command into the state cell.
- **`harness test` reports the loss of more clauses of the round rules of `build-part`**, such as the
  end of the wait at CodeRabbit's limit and the reviewed head of a comment. Each of them could go
  with no failing test.

- **The part `githooks` of `harness test` takes less than half the time where `julia` is on the
  PATH.** In CI it ran close to its limit of 300 s, and a slow runner stopped it with no wrong case.
  Its doctest runs load the standard libraries from Julia's own caches, and its runs of
  `verify-workflows.jl` compile without optimisation. The cases and the limit are the same.

- **The edge catalogue of `build-part` names two edges of values that a line search reuses.** A
  quantity held in a converted form and converted back can carry far more round-off than a fresh
  evaluation, so a plan measures both on ill-conditioned inputs. A record of evaluated points that
  is keyed by the step length misses a point that comes again along a rescaled direction, so a plan
  decides whether "no repeated evaluation" means per step length or per point.

- **`build-part` reads CI and CodeRabbit in every critic round.** The skill opens a draft pull
  request before the critics of round 1, and a failed CI job or a CodeRabbit comment that names a
  defect goes to the fix builder beside the critics' defects, not to a loop that reopens after the
  PASS. This holds for each part that ends in a pull request, not only for a part with a spec-delta
  spec. A job that also fails on `main` is left out only when both runs show the same failing test or
  error, and a job that a manual run skips does not count as passed. A comment of a review of an
  earlier head counts only when it still holds. The wait for CodeRabbit ends 30 minutes after the
  last CI job, when a timer of the frontend's scheduler wakes the skill; in a frontend with no
  scheduler it ends with the critics, the suite and CI. It ends earlier at CodeRabbit's hourly limit,
  which the skill reads in the issue comments of the pull request, and the skill then asks for the
  review once more.
- **`build-part` merges `origin/main` into the branch before each critic round**, where the branch
  lacks a commit of it. A merge with a conflict goes to a builder, and the critic of the next verify
  round gets its remerge diff. After a PASS, the suite, the gate and CI decide on the merged head.
- **The builders finish a draft pull request.** `julia-builder`, `python-builder` and `part-builder`
  replace the body of the branch's pull request and leave `gh pr ready` to their caller; where the
  branch has none, they open one, with a `--title`. Under Antigravity and oh-my-pi they return the
  `gh pr edit` or the `gh pr create` command, which `build-part` runs. `build-part` marks the pull
  request ready when every CI job of the finished head passes.
- **`julia-pr-shepherd` asks CodeRabbit for one review after its last push.**

- **The `gh api` check reads a word of one-letter flags as `gh` does.** `gh api -iX DELETE …` is
  refused, and `gh api -iX PUT …/merge`, `-iXPUT` and `-iq <filter> -X POST …` ask, as the same call
  with separate flags does. Before, the check skipped such a word, so a delete or a merge ran with no
  question. The same holds for `glab api -iX DELETE`. A word with a one-letter flag that the check
  does not know asks. An endpoint that holds a newline no longer counts as a review, a comment or
  another write that passes, so it asks too.

- **The edge catalogue of `build-part` holds two more classes.** An option stored as a `Bool` field
  of a struct that a device kernel takes can stop the default kernel from compiling, so a plan
  decides on a type parameter. A line search with a bracket a few ulps wide can evaluate one step
  twice.

- **The update of a pull request's branch in an own organisation runs without a dialog.** The
  `gh api` check passes a PUT of `pulls/<n>/update-branch` and a POST of
  `actions/runs/<id>/force-cancel` in a repository of an own organisation, as the `allow` rules pass
  `gh pr update-branch` and `gh run cancel`, and a POST of `markdown`, which stores nothing. The
  settings template allows `gh pr ready` and `gh pr reopen` when a `-R` or `--repo` after the number
  names an own organisation, and asks when the call names a second repository after the number, or a
  URL. A merge, a PATCH that closes, reopens or retargets a pull request, the dismissal of a
  review, and an update or a force-cancel in a repository outside the own organisations still ask.

- **Add `top=` to `jsonio.load`, harden `spec-bundle.py`, and cover `changelog.d/` in `julia-pr-shepherd`.** `harness.jsonio.load` (and the guard's copy) accepts an optional keyword-only `top` type matching `jsonio.loads`, letting `scripts/spec-bundle.py` read `--issues-json` through `jsonio.load(path, top=list)` instead of duplicating regular-file and UTF-8 checks; `scripts/spec-bundle.py` shares CommonMark fence tracking in `headings()`, matches cited intermediate directories against globbed `**Files**` entries in `path_overlaps()`, and resolves `--out` paths with `Path.resolve()` and `write_text()`; and `agents/julia-pr-shepherd.md` covers `changelog.d/` fragments alongside `CHANGELOG.md` in Stage 3 and its prohibitions.

- **`mutate.jl` reports UNKNOWN, not CAUGHT, where no test saw the mutant.** A test environment
  that did not load, or a mutant that stopped the package from loading, made `run-tests.jl` exit 1,
  which read as a kill. The test process now records whether the tests began and whether the package
  loads (`RUN_TESTS_STATE`), and the cold runs decide from that record, as the warm mode already
  does for a file that does not load. `pins.jl` reads the same record, so a base that does not load
  is UNKNOWN and no longer FAILS. A smoke mutant that stops the package from loading does not stop
  the list: every warm kill then runs again cold, because a warm worker does not load the package
  again. A result file that an earlier version wrote keeps its CAUGHT for a mutant that stops the
  package from loading: delete the file, which the `result:` line names, and run the list again.
- **A mutant copy leaves out a manifest in `test/` that git does not track.** `TestEnv` merges
  `test/Manifest.toml` into the test environment and can stop with `can not merge projects`. The
  tree hash leaves the file out too, so a plain run does not keep a verdict that was found beside
  such a manifest; `--only` keeps it, so delete the result file or run the list without `--only`.
- **The edge catalogue of `build-part` names two edges of numerical tests:** distinct values from
  `hash` on each supported Julia, and reference tables whose rounding-sensitive cells are found by
  moved starts only.

- **Strip ASCII C0 and DEL control characters from `scripts/screen-pdf.py` TSV fields and span filtering.** Broken PDF font encodings can emit NUL (`\x00`) and C0 control bytes that cause `grep` and text readers to treat the TSV report as binary; `_sanitise_tsv_field` replaces `[\x00-\x1f\x7f]` with spaces before collapsing whitespace, and `is_hidden_span` and `chunk_texts` drop control-only spans.

- **Update agents, skills, rules, and `spec-bundle.py` for `changelog.d/`, GitHub issues, and dedicated follow-up PRs.** `changelog-scribe` writes `changelog.d/` fragments (with Keep-a-Changelog section suffixes in package and sectioned repositories) when `changelog.d/` exists and gains the `write` tool alongside `**/changelog.d/*.md` in OpenCode's edit override; `julia-release` folds fragments via `harness changelog --root <package-dir> --apply` in step 1; `rules/changelog.md` and `rules/known-issues.md` split GitHub code repositories (fragments plus `## Follow-up issues` filed as deduplicated GitHub issues and resolved in dedicated follow-up PRs) from prose repositories (local `KNOWN_ISSUES.md`); builders, critics, `julia-pr-reviewer`, `julia-branch-verifier`, `python-branch-verifier`, `ci-triage`, `arbitrator`, `build-part`, and `instructions/core.md` match that workflow; and `scripts/spec-bundle.py` accepts `--issues-json <file>` to inject only open GitHub issues whose cited paths overlap `**Files**` or whose `#<number>` appears in the spec.

- **Prefer `pymupdf` over deprecated `fitz` and send `think: false` in `scripts/screen-pdf.py`.** Stage 1 imports `pymupdf` first (falling back to `fitz`), avoiding the PyMuPDF 2.3 deprecation warning, and Stage 3 sets `"think": false` on `/api/chat` so thinking guardian models (`granite4.1-guardian:8b`) score custom criteria directly without overriding them in a reasoning trace.

- **Add `scripts/screen-pdf.py` to screen PDFs for text addressed to an AI agent or reviewer.**
  The script runs three stages (PyMuPDF white/near-white and sub-2 pt hidden-text detection, a
  deterministic keyword prefilter, and a local Ollama guardian classifier using `logprobs`), prints
  one TSV row per flagged passage capped at 300 characters without modifying inputs or blocking,
  refuses non-localhost Ollama URLs, and includes a cold-process `--measure` mode that reports
  false alarms, seeded hits, time per chunk, and a one-line verdict against the false-alarm
  (`< 1%`) and seeded-hit (`> 90%`) bounds.

- **Omit `merge_queue` on personal user-owned repositories in `harness ci-protection`.** `resolve()` now queries `owner { __typename }` and only adds GitHub's `merge_queue` rule to organisation-owned repositories, preventing `Invalid rule 'merge_queue'` validation errors on user-owned repositories.

- **Remove `KNOWN_ISSUES.md` and gate the checkout anchor check in `lib/harness/docs.py`.**
  Open defects move from the root `KNOWN_ISSUES.md` file to GitHub issues so parallel pull
  requests do not collide on a single file. `lib/harness/docs.py` keeps `citation_problems` and
  all of its fixture unit cases intact while gating the checkout read on `KNOWN_ISSUES.is_file()`
  via `checkout_known_issues_cases`, with unit tests covering both the absent and present paths.

- **The guard answers `allow` on a pass for Antigravity's `webview_browser`.** The built-in
  browser tool has no tool-level "Always Allow" grant in the app, where Browser Actuation Rules
  (`execute_url`, `download_url`) govern its domains and downloads, so the guard's `ask` prompted
  on every browser step. `webview_browser` joins `WEB_TOOLS`, so the web, token and path checks
  still read its arguments and refuse a call that carries an identity, a token or a denied path.

- **The Julia pre-commit hook strips `GIT_GLOB_PATHSPECS`, `GIT_LITERAL_PATHSPECS` and
  `GIT_NOGLOB_PATHSPECS` when listing staged files (K154).** Both `githooks/pre-commit` and
  `staged()` in `githooks/pre-commit.jl` clear these pathspec variables around their `git diff
  --cached` calls so staged `.jl` files below the repository root are no longer skipped when any
  of the three variables is set in the environment.
- **`scripts/test-layout.jl` fixes group-name validation, prefix-pair line tracking, type
  inference and stale wording (K168, K171, K182, K183).** `CI_GROUP_NAME` now anchors the end of
  a group name with `\z` instead of `$` so names ending in a newline are rejected (K182);
  `tests_lines` selects the label child for prefix `(=>)(label, path)` pairs so D10 checks the
  label's line (K183); `ci_groups`, `ci_workflows` and `ci_once` assert `::Vector{String}` on TOML
  list conversions so their return types and `ci_options`'s infer concretely (K171); and three
  comments and docstrings now refer to "an empty selection" instead of "an empty `ARGS`" (K168).

## 2026-12

- **Core Python, OpenCode adapter, and agentbox probe fixes (K73, K80, K97, K142, K146, K152, K170, K189).**
  `adapters/opencode/opencode.jsonc` drops the stale citation to a private task file (K73).
  `adapters/opencode/UNDER-OPENCODE.md` and its expected fixtures now use the number-neutral
  phrasing "Claude Code preloads an agent's skills; OpenCode does not." so single-skill agents read
  naturally (K97). `expand_home` in `lib/harness/profile.py` refuses an empty `HOME` with a
  `HarnessError` instead of resolving to `/` through `Path.home()` (K80). `install_tree` in
  `lib/harness/setup.py` cleans old versions with `remove_others` so stray files (such as
  `.DS_Store`) and symlinks do not fail the install after linking (K142). `unchosen` in
  `lib/harness/doctor.py` includes `~/.config/claudex/settings.json` in the Claude Code layer check
  so a leftover claudex settings file emits a WARN (K170). `harness worktree --help` in
  `lib/harness/worktree.py` now says "no WorktreeCreate event" to match the module docstring and
  frontend deltas (K189). In `scripts/probe-agentbox.py`, `ask_row` computes `expected` from
  `ask.holds` before handling timeouts so `holds=False` timeouts report `lacks <word>` (K146), and
  `error_head(out, err="")` splits stdout and stderr separately so a leading `error:` line on stderr
  is not glued onto stdout when stdout lacks a trailing newline (K152).

- **The `gh api` guard check keeps the strongest verdict across compound commands (K119).**
  `verdict_of` in `hooks/guard/gh_api_writes.py` now accumulates verdicts with `strongest` across
  every `gh api` and `glab api` part instead of returning on the first `ask` or `foreign`, so a
  compound command such as a `POST` followed by a `DELETE` is refused instead of asking.
- **The worktree hook refuses NUL bytes in `WorktreeRemove` paths and non-ASCII digits in manifest
  versions cleanly (K172, K191).** `remove` in `hooks/worktree.py` rejects a `worktree_path`
  containing a NUL byte with `Refusal` before `Path.resolve()`, avoiding an unhandled `ValueError`
  traceback, and `parse_version` requires ASCII digits (`p.isascii() and p.isdigit()`) so
  non-ASCII digit characters such as `"1.²"` return `None` instead of crashing `copy_manifest`.
- **`srt_settings` raises `HarnessError` for an unknown frontend (K137).** `lib/harness/sandbox.py`
  now checks `frontend not in policy.frontends` before indexing `policy.frontends`, reporting a
  one-line refusal instead of a bare `KeyError`.
- **`agentbox` validates the worktree broker's port range in the C locale, with regression coverage
  for the 5-second wait loop and locale collation (K271, K272, K273).** `address()` in
  `sandbox/agentbox` sets `LC_ALL=C` so its bracket patterns stay locale-independent and rejects
  empty, leading-zero, non-digit, over-5-digit, zero, and above-65535 ports. `broker_cases` in
  `lib/harness/sandbox.py` adds port boundary cases (`0`, `1`, `65535`, `65536`, `99999999`), a
  counting `sleep` stub verifying 50 iterations of `sleep 0.1`, and `LC_ALL=en_US.UTF-8` checks.

- **Sectioned `changelog.d/` fragments, `Changelog: none` parity, and direct `CHANGELOG.md` edit
  enforcement.** `harness changelog` accepts `--root` and `--heading`, matches package unreleased
  headings (`## [Unreleased]` and `## [Unreleased] — targeting X.Y.Z`), groups `.breaking.md`,
  `.feature.md`, `.fix.md`, and `.changed.md` fragments into canonical Keep-a-Changelog subsections
  (normalising `.fix.md` under `### Fixes` when `CHANGELOG.md` already uses that heading and
  merging without duplicate subsections), and honours `Changelog: none` commit trailers in
  `--check BASE`. `githooks/check.jl` refuses direct `CHANGELOG.md` edits in repositories that hold
  `changelog.d/` except on release commits (version bump and deleted fragments) or rollup commits
  (deleted fragments with no `src/` or `ext/` change), and requires recognised section suffixes for
  fragments when `Project.toml` names a package. `githooks/release-notes.jl` refuses to build
  release notes when any `changelog.d/*.md` fragment other than `README.md` remains un-folded.

- **Add `scripts/migrate-known-issues.py` to parse `KNOWN_ISSUES.md` files, sync GitHub labels,
  and migrate issues idempotently.** The script parses all five `KNOWN_ISSUES.md` heading formats
  with CommonMark fence tracking, normalises compound and annotated `kind` fields into the
  canonical `kind:*` labels, enforces `--allowed-owners` (defaulting to `Profile.org`) before
  invoking `gh`, defaults to dry-run without `--apply`, skips already-migrated IDs via `[<ID>]`
  and `Legacy ID: <ID>`, passes issue bodies via `--body-file`, and writes `legacy_id -> #number`
  to `--map-out` on `--apply`.

- **GitHub Merge Queue support in the canonical CI workflow, workflow verifier, and branch-protection
  rulesets.** The canonical `CI.yml` now triggers on `merge_group` and computes the same short test
  matrix for `merge_group` as for `pull_request` (matching `Downgrade.yml`'s `groups` job while
  keeping `Static checks` on `pull_request` only), so queued pull requests report every required
  status check without hanging. `verify-workflows.jl` verifies that `CI.yml` declares `merge_group`
  under `on:`, preventing `harness ci-protection --apply` from enabling a merge queue on a
  repository with an older workflow. `harness ci-protection` now appends GitHub's `merge_queue`
  rule (`MERGE`, `ALLGREEN`, 250-minute check response timeout) to `Packages/` and `Experiments/`
  rulesets while omitting it from the Harness repository itself, whose `changelog fragment` check
  runs on `pull_request` only. For extra workflows listed in `test/ci-groups.toml`'s `workflows`,
  `harness ci-protection` also fails closed when a workflow lacks an unconditional `merge_group`
  trigger or gates a job on `if: github.event_name == 'pull_request'`.

- **`test-layout.jl` has an advisory `--check-order` flag that checks alphabetical test ordering
  per group.** Within each group of `TESTS` (parallel form) and each `if "<group>" in GROUPS` block
  (serial form), `--check-order` verifies that normalised forward-slash relative paths are sorted in
  standard UTF-8 code point order (`<=`), emitting `<repo>: [order] ...` lines and exiting 1 when a
  group is unsorted. Groups are checked independently, 0- and 1-entry groups pass, duplicate paths
  do not crash the check, and plain `--check` stays non-blocking on entry order so existing unsorted
  repositories do not break.

- **`skills/build-part/edges.md` names two more edge classes that the loops found.** A loss
  reported as a share of a sum that overflows, which reads as 0; and a field that a step resets
  before its rollback begins, so a throw in the first substep loses the old value.
  The count of the section in `docs/src/agentic/edges.md` is 115.
- **`KNOWN_ISSUES.md` records two gaps of `gate.jl` with mutant lists.** K285: a list runs only
  against the mirror test files, also where the spec names another file for a mutant. K286: a list
  that gets many test files passes the 600 s of a cold run and ends as UNKNOWN.

- **The new optional profile key `cuda_memory_limit` limits the CUDA device memory of each Julia
  session of Kaimon on Linux.** `kaimon.service` sets `JULIA_CUDA_HARD_MEMORY_LIMIT` to it, such as
  `80GiB`, and to `0`, no limit, without the key. On a machine with 121 GiB of memory that the GPU
  shares, one CUDA job used all of it three times in an evening, and each time the kernel's
  out-of-memory killer ended the desktop session. The limit does not count unified or host memory.
  It holds for each process, so two large sessions together can still fill the memory.
  `kaimon.plist` does not set it. Add the key after the update: an earlier harness refuses a
  profile that holds it.

- **Require `test/quality/explicit_imports.jl` in every Julia package under rule D4.** `scripts/test-layout.jl` reports a D4 violation when `test/quality/explicit_imports.jl` is absent, matching `test/quality/aqua.jl`, so pre-commit and layout checks keep ExplicitImports uniform across packages; `rules/julia-tests.md` also documents merging extension ignore tuples into the root `test_explicit_imports` call for reused `ParallelTestRunner` workers.

- **The edge catalogue of `build-part` holds four more classes of allocation-check migrations.**
  The additions cover stateful solvers and integrators measured across repeated warm calls without
  resetting mutable state, unescaped probe or mutant allocations that Julia 1.13 escape analysis or
  dead-code elimination removes, minimum-of-`n` helper unit tests that never make the final reading
  the sole clean call, and census-based test migrations whose counts drift after concurrent merges
  on `origin/main`. The count of the section in `docs/src/agentic/edges.md` is 98.

- **`harness wiki-lint` checks the paths into `Formal/` and `Reports/`.** A backticked path that
  starts with one of them was no path to the lint, so a note could name a missing file there without
  a finding. A missing one is now a `path` WARN, and a line citation past the end of its file an
  ERROR. A Lean library keeps its sources in a directory of its own name, so a path that is
  relative to the repository resolves too: `Formal/A.lean` can name `Formal/Formal/A.lean`. A case
  of `repos.py` fails when a group or a fixed repository of `harness repos` is missing from the
  lint's list.

- **`private-data.md` says what `harness repos sync` covers.** The page said that it pulls and
  pushes every repository of the tree; without a selection it takes the packages and the
  experiments.

- **The queries of five skills carry their object in the triggering test.** `math-verify`,
  `julia-surgical-fix`, `julia-package-audit`, `julia-performance` and `plan-parts` had queries such
  as "check this identity". On the ten `load` queries of `math-verify`, every session asked for the
  missing object and loaded no skill, so its 0 of 10 measured the queries, not the description. Each
  query now holds a formula, a line of code, a finding or a path. A rate of these five skills does
  not compare with an earlier one.
- **`harness skill-triggers --apply` starts its sessions with `agentbox claude`.** The guard refuses
  the tool calls of a `claude` outside `agentbox`, so a session that read a file first was stopped.
  A timeout or a Ctrl-C stops the whole session, also the `claude` behind `agentbox`.
- **`harness skill-triggers --apply` stops when a session cannot log in or `agentbox` refuses to
  start it.** It prints the message and exits 2. Before, a run without a login sent every query
  twice and reported UNKNOWN without the cause.

- **`harness clone` and `harness repos` cover `Latex/`, `Formal/` and the repositories of
  `Reports/`.** The repository table refused these keys, so a second machine needed a `git clone` by
  hand for each, and a paper does not build without the shared preamble in `Latex/`. `latex` and
  `formal` are fixed repositories and `reports` is a group: add them to `repositories.toml`. Without
  a selection, `clone`, `repos status` and `repos pull` take them too; `repos push` and `repos sync`
  still take `packages` and `experiments`. The fixed repositories are a list of their own in
  `repos.py`, so `harness wiki-lint-hook` installs its hook into the same four repositories as
  before.

- **The edge catalogue of `build-part` holds three more classes of a numerical method that rounding
  breaks.** The first is an invariance test on a state cut to a rank between two nearly equal
  weights. The second is an invariant bounded by a multiple of `eps(T)` after steps of an iterative
  implicit solve. Both passed locally and failed on some x86 runners of CI. The third is one
  round-off bound for several components, taken from the largest of them, which hides a variation of
  order 1 in another. The count of the section in `docs/src/agentic/edges.md` is 113.

- **Record four numerical edge classes in `skills/build-part/edges.md`.** Adds entries for `LinearAlgebra.norm` on `Float16`/subnormal-square ranges and empty `Iterators.map` views, `ForwardDiff` lexicographic `Dual(0, 1) > 0` positivity guards, `ForwardDiff.Tag` registration and `Dual{Nothing, Bool, 1}` setup probes, and graded non-uniform mesh overflow guards.

- **Cap macOS `ParallelTestRunner` workers at two in `CI.yml`.** `test-other` sets `PTR_NUM_JOBS` to `2` on `macOS-latest` and `4` on `windows-latest`, while `test` and `prerelease` keep `4` on `ubuntu-latest`, so concurrent Julia workers stay within the 7 GB RAM limit of hosted macOS runners and avoid swap and GC thrashing.

- **The guard answers `allow` on a pass for Antigravity's `finish`, as for its other agent tools.**
  A subagent with a structured output ends with this call, which carries only `result` and has no
  "Always Allow" grant in the app. The guard's `ask` prompted on every such end, as `tool:finish`,
  and a prompt that nobody answered timed out, so the subagent returned its result as plain text. A
  denial or ask from any check still wins.

- **Record three allocation-check edge classes in `skills/build-part/edges.md`.** Adds entries for macOS `libmalloc`'s 2 MiB large-block reuse threshold, final-reading and keyword coverage in `min_allocated` unit tests, and compiler-elidable `SubArray` view controls that drop to `0` B on Julia 1.14+.

- **Add periodic wrapping-discontinuity fixture edge to `skills/build-part/edges.md`.** Records
  the 1-ulp Brillouin zone boundary sign flip in linear moments found by Julia nightly CI and
  prescribes a divergence-free offset plus `±eps(T)` perturbation guard.

- **The docs build passes the site check again after the `julia-structure` skill left the
  harness.** The table of structural questions in `docs/src/components/scripts.md` links the
  renamed heading of `julia-callers.jl`, and `docs/figures/calls.toml` lists the `plan-parts` and
  `editor` spawns first, so that the figure of every spawn has no crossing edges. The header of
  `calls.toml` says that the order of its entries sets the rows of a downward figure.

- **Standardise `test/quality/explicit_imports.jl` in `rules/julia-tests.md` and `scripts/test-layout.jl`.** Adds the uniform ExplicitImports rule and file template to `rules/julia-tests.md`, rejects ExplicitImports inside `test/quality/aqua.jl`, and checks the group, `test/Project.toml` dependency, `test_explicit_imports` call, standalone `check_*` calls, and public-check flags whenever `test/quality/explicit_imports.jl` exists.

- **`julia-callers.jl` finds a call made inside a closure** — a comprehension, a generator, a `do`
  block or an anonymous function. Such a call is in a method of the closure's type, and the module
  binding of a closure type holds the type and no instance, so the walk, which kept only values
  that are a `Function`, never scanned it: `callers` missed the caller, and `dead` reported a
  function called only inside a closure as dead. The script takes the methods of each closure type
  of the target modules from the method table by signature, and reports the call under the name of
  the outermost method that constructs the closure. The call method of a callable struct that
  subtypes `Function` is found too, under the struct's name. `julia-callers-test.jl` checks every
  kind of closure, a module-qualified method of a `Base` function, a callable struct, `dead`, and a
  local variable that shares the function's name; CI and the pre-push hook run it.

- **The skill `julia-structure` is gone; its content is a reference section of the docs.** Two
  controlled trials, 44 sub-agent runs over four question classes (definition counts, dispatch,
  callers, methods that `@eval` builds), measured no effect of the skill on accuracy, and it
  changed the route of one run in 24: a session loads the package or reads the text without it.
  A skill costs context in every session's listing, so it goes. The section "Structural questions
  about Julia code" of the page Scripts keeps what a reader needs: which tool answers which
  question, what each tool is blind to, and why an empty result is unknown. `julia-builder` and
  `julia-pr-reviewer` no longer preload the skill, `rules/julia-code.md` points at the section,
  and the install, the settings proposal, the OpenCode permissions and the skill-trigger queries
  drop it. `harness install` reports each installed copy as `EXTRA` and leaves it; remove those
  by hand.

- **The edge catalogue has a section for ports of formal proofs.** It names three defect classes
  that critics found late in Lean ports: unused imports kept from a prototype, a docstring that
  states more than its theorem, and a findings check whose required list comes from prose.

- **Verify doctest reachability in the canonical `CI.yml` `doctest` job.** After `doctest(m)`, the
  job compares the `jldoctest` blocks reached by Documenter's module walk against the `jldoctest`
  fences written in `src/` per file, prints the `src/` and `docs/src/` counts, and fails on any
  mismatch so an un-included file or a detached docstring cannot pass silently behind
  `Pass 1 | Total 1`.

- **Require minimum-of-warm-readings allocation checks and block bare `@allocated` in `@test`.** `rules/julia-tests.md` states the function-barrier convention (`min_allocated` in `test/helpers/allocations.jl`, default 5 warm readings after warm-up, with stateful-call handling and a positive control), and the new `error`-severity ast-grep rule `test-bare-allocated` blocks bare `@allocated` or `@allocations` inside `@test` or `@test_broken` on added lines under `test/`.

- **`skills/build-part/edges.md` adds a numerical edge for a precision wider than `Float64`.**
  A part that moves a path from a local copy to a dependency's routine that only LAPACK types
  reach can break a `BigFloat` caller that the base accepted. A spec that decides only `Float32`
  and `Float16` leaves that type open, so the part now decides every element type the base
  accepts. The docs page on edges counts 105 entries for a numerical method.

- **The edge catalogue of `build-part` lists two new classes under *A type or an interface*.** One
  covers an allocation ratio test against a fresh-buffer step after moving an allocation into the
  buffer constructor, where a mutant counts the moved allocation twice in the denominator; the
  other covers `merge` of a `NamedTuple` with a small-`Union` value widening to abstract
  `NamedTuple`.
- **The docs page on edges counts 54 entries for a type or an interface**, matching the two new
  entries.

- **Shared Julia depot caches across test groups and events in `CI.yml` and `Downgrade.yml`.** Setting `include-matrix: false` with an explicit `cache-name` per platform, architecture, Julia alias and coverage mode prevents split test groups from duplicating 600 MB–1 GB depots and evicting each other at GitHub's 10 GB repository cache cap.
- **Full-core `ParallelTestRunner` workers with single-threaded OpenBLAS in `CI.yml` and `Downgrade.yml`.** Setting `PTR_NUM_JOBS` to the runner's core count (`4` on Ubuntu and Windows, `3` on macOS) and `OPENBLAS_NUM_THREADS: 1` lets parallel test suites use every core without BLAS oversubscription while keeping `JULIA_NUM_THREADS: 2` for threading tests.
- **Automatic skip of duplicate `min == 1` runs in `CI.yml`.** When `min` resolves to the same Julia release as `1`, `test` and `test-other` emit a notice and skip caching, building and running the suite while keeping the required status check names.

- **Lean runs under `agentbox`.** The srt read allowlist of `sandbox/policy.toml` names `~/.elan`,
  elan's home with the Lean toolchains. Without it, every frontend under `agentbox` failed with
  `error: could not create home directory: '~/.elan'` on each `lean` and `lake`, and the `lean-lsp`
  MCP server, which runs inside srt there, could not start `lake serve`. The read is enough:
  `lake` and `lean` run with a read-only elan home. `settings/network.toml` adds the Lean hosts to
  `infrastructure`: Lake's Reservoir index (`reservoir.lean-lang.org`), Mathlib's build cache
  (`cache.mathlib.org`) and the four search services of `lean-lsp-mcp` (`leansearch.net`,
  `loogle.lean-lang.org`, `lean-lsp-proxy.leanfinder.workers.dev`, `leanpremise.net`), so that a
  sandboxed command and every `agentbox` frontend reach them. elan's release host is not listed:
  elan installs no toolchain inside the sandbox, where its home is read-only. Antigravity's own
  terminal sandbox, which mounts only the workspace, still hides `~/.elan`; this change does not
  reach it.

- **The edge catalogue of `build-part` names two classes that a claims registry met.** A
  printed snapshot that pins names the compiler generates, and a formal statement that shows its
  source's statement in another setting; a spec now decides both before the build.

- **The sandbox allows writes to the cache and the data directory of Quarto**,
  `~/Library/Caches/quarto` and `~/Library/Application Support/quarto`. Quarto (1.11.9) runs on
  Deno, which creates the cache directory with `mkdir` at start. The sandbox refused the write, so
  every Quarto command that starts Deno, even `quarto --help`, failed in a session with
  `PermissionDenied: Operation not permitted (os error 1)`. Only `quarto --version` and
  `quarto --paths` passed, because the shell launcher answers them without Deno. The data
  directory holds the tools that `quarto install` adds, such as a headless Chromium and veraPDF,
  and the records of `quarto publish`. Both entries are in the `allowWrite` list of the settings
  template, the source for Claude Code, claudex, and the srt settings of every agentbox frontend
  (opencode, omp, antigravity); the srt read allowlist of `sandbox/policy.toml` names the data
  directory too, so the fix reaches all of them. `harness update --apply` picks it up.

- **The guard answers `allow` on a pass for Antigravity's `search_web`.** The app has no "Always
  Allow" grant for the web search, so the guard's `ask` prompted on every search, and Claude Code's
  template already allows `WebSearch`. The web check still reads the query and refuses one that
  carries an identity or a token. `read_url_content` keeps `ask`, so the app's `read_url(<host>)`
  grants still decide which hosts a fetch reaches.

- **`skills/build-part/edges.md` lists a continued run held to the tolerance of a single run.**
  A run split at a step and continued differs from one run by a few ulp at the restart, and a
  projection that carries its last correction doubles that difference at each step, so a fixed
  `8 eps` failed after 10 steps. The edge asks for a bound derived from the growth per step, with
  the guarded defect still far outside it.
- **`skills/build-part/edges.md` lists a regular expression passed to `awk` through `-v`.** `awk`
  processes the escapes of a `-v` value, so gawk turns `\(` into `(`, a group, and a check for a literal
  `(` fails on a correct tree. The edge asks for the expression through the environment, read as
  `ENVIRON["re"]`, and one run of the check on a tree that must pass.
- **The docs page on edges counts 104 entries for a numerical method and 79 for a tool that reads
  files**, with the two new entries.

- **`spec-validate.py --repo`, and so `spec-gate.py`, runs the premises of a Lake project without
  a fetch.** The base that `git archive` exports had no `.lake/packages`, so the first
  `lake env lean` premise made Lake fetch every package; the sandbox refused it, and the gate on a
  Mathlib project's plan hung past 300 s. The validator links the main checkout's packages directory into the
  export when the base's `lean-toolchain` and the revisions of its `lake-manifest.json` match it,
  and runs `lake build` there before the premises, because `lake env lean` builds no module of the
  base; on a Mathlib project of 35 modules the build takes 22 s, and the gate on four parts 82 s. Where they do not match, no premise runs and the part is
  `UNMEASURED lake`, with a `lake:` line that names the reason. A failed build is a rule-9 error;
  a build past 300 s is unmeasured, and its whole process group is killed, so no `lean` worker
  goes on writing through the link into the main checkout's packages.

- **`run-tests.jl` leaves no test process behind when a caller ends it.** Each julia that it
  starts leads a process group of its own, beside a watchdog that sends SIGKILL to the group
  10 s after `run-tests.jl` ends. Before, a timeout that ended `run-tests.jl` left its test
  process running: a julia that gets SIGTERM inside a test run can hang in its exit, and one that
  gets no signal runs on. Such processes were re-parented to `launchd` and stayed for hours, about
  70 of them on one machine in one day. A cold run of `mutate.jl` that passes its time limit now
  ends its test process through this watchdog, up to 11 s after the kill.

- **`skills/build-part/edges.md` lists a call that clears state and then validates a later
  argument.** A review found a run that reset its carried caches before the step's constructor
  rejected a forwarded keyword, so a caller that caught the error and continued the run started
  from cleared state. The edge asks for every check before the first write, and a refused call
  followed by a continuation compared with one run.

- **`edges.md` names an occupied check that tests only some of what the writer creates.** A
  builder and a critic test a target that holds only the writer's marker, such as an attribute,
  so a write no longer fails after the rest of the layout exists. The docs page on edges counts 51
  entries for a type or an interface.

- **`skills/build-part/edges.md` lists a view that shares a mutable cache, run more than once.**
  A critic found an ensemble whose members after the first ended `Success` 7.6 % off their own
  runs, because each member's view shared the integrator's cache and a step read the previous
  run's last state. The edge asks for a second run of one object and two identical members.

- **The copy of a package is Julia's own `readdir` and `cp`, not rsync, so it no longer stops at
  its destination in a sandbox that refuses rsync's `change_dir` (K254).** In such a sandbox,
  rsync, Homebrew's and the system's alike, cannot enter a new directory under
  `~/Research/.scratch`, even after a `cd` into it, while a Julia `cp` writes there; `mutate.jl`,
  `pins.jl`, `run-tests.jl` and `dispatch-delta.jl` stopped at their copy, and the critics copied
  by hand. The new `scripts/copy-tree.jl` holds the copy, `copy_tree`, and its patterns,
  `LEFT_OUT`: `.git`, `.claude`, `.githooks` and each name whose read the sandbox denies, at any
  depth and in any case of its letters, matched before any `stat`. The four scripts call it in
  place of `copy_command`, and the critic's copy in *A warm session for probes* of
  `skills/build-part/evidence.md` is `julia --startup-file=no ~/Research/Harness/scripts/copy-tree.jl <worktree> <round directory>/tree`.
  rsync is no longer a dependency: `harness setup` and `harness doctor` no longer name it. The
  cases of `harness test script_cases` read `LEFT_OUT` and check it against the fixture and each
  `Read(**/…)` entry of the settings; `run-tests-test.jl` runs the copy.

- **`gate.jl` runs a named list of a file with no test mirror on the test files that name the
  function its mutants change.** It took the test files that name a name that the file alone
  defines, and a mutant that changes one method of a function with methods in several files
  changes no such name. In one package, 6 mutants of one-line methods of a tolerance default ran
  on 7 test files that name the method types, and all 6 survived; the tests that pin the defaults
  call the options function that calls the changed one, and lie in the `slow` group. In another,
  12 mutants of such methods ran on 8 large test files, and 9 reached the time limit of 600 s. Now
  a file with no mirror gets the test files, of any group, that name a function that holds a
  mutant's edit; where none does, those that name a function of `src/` or `ext/` that calls one;
  and only then the earlier rules. The detail line in `gate.md` names the rule and the functions.
  In the first package the units become the one test file that calls the options function, and
  `mutate.jl --warm` on it gives 6 of 6 CAUGHT. In the second the units become 3 test files
  instead of 8, and the run ends in 35 minutes with no UNKNOWN: the 6 mutants of the mirrored file
  are CAUGHT, and the 6 of the file with no mirror survive. The test that pins those reaches the
  changed functions only through another package's constructor and names none of them, so no rule
  by name finds it; `--units` names it.
  `mutate.jl` finds the changed functions with the same function as its smoke mutant.
  `gate-test.jl` checks a changed method of a function with methods in two files, a qualified
  method, a caller, a test in the `slow` group, and the fallback for an edit outside a function;
  each check but the fallback fails before the fix.

- **The edge catalogue names the placement of a whole-source test check.** A check of all of
  `src/` in one source file's mirror runs under `affected` only when that file's directory
  changes; `test/quality/` runs on any `.jl` change. `mutate.jl --warm` leaves those files out
  of its coverage and warm runs, so a quality check's mutants run with `--list`.

- **`edges.md` names a guarantee stated for a method that another package's entry point wraps.**
  A builder and a critic then call each forwarding entry point with its own defaults before the
  text states a guarantee for it. The docs page on edges counts 49 entries for a type or an
  interface.

- **`harness doctor`'s `OpenCode` line gives the version in a session's sandbox.** It runs
  `opencode --version` in the same kind of temporary directory as the `OpenCode config` and
  `OpenCode agents` checks; with the default one the sandbox refused OpenCode's log, and the line
  was always a `SKIP` there.

- **`harness doctor` checks OpenCode's own resolution of the installed configuration.** Two lines
  after `OpenCode directory`, `OpenCode config` and `OpenCode agents`, run
  `opencode debug config --standalone` and `opencode debug agents --standalone`: the first fails
  where `opencode.jsonc` holds no permission rule of effect `deny`, the second where a file of the
  agents directory has no agent, or where an agent allows `shell` or `*` after its first `shell`
  deny, which OpenCode's last-match rule lets mask the deny. Both run with OpenCode's data, state
  and cache in a temporary directory that `doctor` removes, so they also run in a session's
  sandbox.

- **OpenCode's `AGENTS.md` says what a refusal returns on OpenCode 2.4.6.** A command that a
  permission rule blocks returns the one line `Permission denied: shell`, which names no rule; the
  section *A refusal is expensive*, now *A refusal names no rule*, said it returned the whole
  matching rule list, about 6,000 tokens. A probe on 2.4.6 under `agentbox` gave the one line for
  a plain deny, a deny behind `cd . &&` and a deny under `--auto`.
- **K76 is narrowed.** In the source of OpenCode 2.4.6 a whole-tool deny keeps the tool out of
  the `execute` inventory too, so such a deny binds inside `execute`; what stays unmeasured is a
  rule with a narrower resource, or an `ask`, for a tool that `execute` calls.

- **K277 leaves `KNOWN_ISSUES.md`: `agentbox omp` starts on Linux with oh-my-pi 19.6.0.** Its
  session lock no longer opens a Unix socket, which srt's seccomp filter refuses. On the Spark,
  `agentbox omp -p "Reply OK" --model gwdg/glm-5.3` answers `OK`, and so does the same command on
  macOS. No harness code changes.

- **The guard's docs name a `fetch` in OpenCode's `execute` code as beyond the web check, and
  K284 records it.** Code mode gives that code `fetch` as an extension, not as a tool, so no
  `execute.before` event fires and no check reads the request. The user accepts the gap.

- **`KNOWN_ISSUES.md` records three defects that task files held: K281, K282 and K283.** K281: the
  install's "behind origin/main" warning tells a pinned checkout to `git pull`. K282:
  `harness install --apply` leaves the update job's copy of `julia-update.jl` stale. K283: the
  registry hook's remedy does not end its warning while an older Julia writes `General.tar.gz`.
- **`core.md` reads "not a build's" and "a run's" in its sentence on pipes.** The sentence stands
  after a paragraph about zsh, so "the build" and "the run" named nothing.

- **Six branches of the pre-push hook and the worktree hook's `GIT_DIR` pin have a case that
  fails when they change.** A branch push whose remote SHA holds a commit that no remote branch
  holds, and a push to `main` that finds a leak, that fails the suite, that sends no commit, that
  sends one commit on an old `main`, or that changes `Project.toml`, each have a case of the
  `profile` part. The `probe:payloads` case of the worktree hook sets a `GIT_DIR` in the caller's
  environment. Each mutant of K112 and K179 is killed, and so is the mutant of K84, which the kit
  case already killed. The three entries leave `KNOWN_ISSUES.md`.

- **The guard answers `allow` on a pass for Antigravity's `invoke_subagent`, as for its other agent
  tools.** The call carries only `Prompt`, `Role` and `TypeName` and has no "Always Allow" grant in
  the app, so the guard's `ask` prompted on every subagent start. Each tool call of the subagent
  passes the guard on its own, and the path list still refuses a call that names a denied path.

- **The guard's refusal messages, four agent definitions and the docs name the measured failure of
  a sandboxed `gh`: it cannot read its token and stops with `gh auth login`.** With the trust
  service allowed in Claude Code's sandbox, a nested `gh` under `claudex` no longer reaches a TLS
  check: the sandbox hides `~/.config/gh/hosts.yml` and the token store, and `gh` exits 4. The
  texts named `x509: OSStatus -26276` or a network failure, which no longer occur there.

- **The guard answers `allow` on a pass for Antigravity's agent tools `send_message`, `schedule`,
  `manage_task` and `manage_subagents`, as for its progress-display tools.** These tools carry no
  path, command or network request and have no "Always Allow" grant in the app, so the guard's
  `ask` prompted on every call, such as `Allow running send_message?`. A denial or ask from any
  check still wins.

- **Claude Code's own sandbox allows the macOS trust service `com.apple.trustd.agent`, through
  `network.allowMachLookup` of the settings template.** Under `claudex`, Julia's `libcurl` and Go
  programs such as `gh` check a TLS certificate through this service on macOS, so without it `Pkg`
  could not update a registry or a dependency (`unable to get local issuer certificate`), and a
  nested `gh` failed with `x509: OSStatus -26276`. The `agentbox` files already allowed it.

- **`harness trust` checks and writes claudex's `~/.config/claudex/.claude.json` as well as
  `~/.claude.json`.** claudex runs Claude Code with `CLAUDE_CONFIG_DIR=~/.config/claudex`, where
  Claude Code keeps workspace trust, so `harness trust` printed `0 untrusted` while every
  repository raised a trust dialog in claudex. Each untrusted line names its file; a missing
  claudex file is skipped.

- **`build-part`'s `edges.md` lists two more input classes of a type or an interface.** An index
  guard `i isa Integer && i ≥ 1` accepts `Bool`, and a guard on a collection of index pairs that
  skips the container type and each pair's length throws a `BoundsError` or a `MethodError` in place
  of the promised `ArgumentError`; a plan now decides both at the edges.

- **`skills/build-part/edges.md` adds two edge classes from part MT1 of a metriplectic MHD plan.**
  One covers a power-of-two `ldexp` rescaling of an input that carries a dual-number tangent, which
  overflows the dual intermediates near `floatmin`. The other covers a no-mutation test that
  snapshots an uninitialised output buffer, whose `NaN` bit patterns make `NaN == NaN` fail
  intermittently.

- **The edge catalogue names three classes of a smooth numerical formula, two of them under
  automatic differentiation.** A multiplicative selector at a point a model produces exactly, an
  intermediate that overflows on the way to a finite result, and a relative bound that fails where
  an intermediate is subnormal: a plan now decides each at plan time instead of a critic finding it
  one round at a time.

- **`run-tests.jl <package> affected` and `select` refuse a base that starts with `-`.** The second
  word went to `git diff` as the base, so `affected --list` failed with git's own usage text, and
  another flag could change what `git diff` reports. Now such a word stops the run with exit 2 and
  one line that names it and says that `select` lists what `affected` would run.
  `run-tests-test.jl` checks both modes with `--list` and `-p`, and fails before the fix.

- **`build-part`'s edges list names four classes that a coadjoint-orbit plan found late.** The
  numerical section adds the error path of the second of two symmetric substeps, a conservation
  bound whose drift grows with the step count, and an invariant on a branch that caps the state;
  the interface section adds a garbage collection inside the measured call of an `@allocated`
  bound. A spec writer and a critic now see each class before the loop finds it again.

- **Antigravity's guard answers `allow` for `update_focus` and `update_steps` when every check
  passes.** Both tools only update the live progress display and have no "Always Allow" grant in the
  app, so answering `ask` prompted the user on every call even in Auto mode. A denial or ask from
  any check still wins, and every tool outside the guard's allow list keeps `ask` so Antigravity's
  own permission policy decides.

- **OpenCode and oh-my-pi are told which sandbox holds them.** Their deltas said "There is no
  sandbox" and that the network lists apply to Claude Code only, which is false under `agentbox`:
  an OpenCode session under it refused a harmless probe because "this environment has no sandbox".
  `OPENCODE-DELTA.md` and `OMP-DELTA.md` now say that under `agentbox` (`AGENTBOX=1`) srt holds the
  frontend and reaches only the hosts of `network.toml`, and on Linux hides the credential files and
  masks the keys and tokens, and that without `agentbox` there is no sandbox. The line of each
  sub-agent with a shell says that Claude Code's sandbox does not hold the session, and points to
  the global `AGENTS.md`.

- **`skills/build-part/edges.md` lists four found-late classes of a renderer that turns provider
  keys into masked variables and read allows.** Under *A part that predicts what another tool
  reads or does*: a reserved prefix written with its separator, which misses the bare name; a read
  allow derived from a path that the user names for one file, which opens a directory's tree; and
  a probe whose expectation stays fixed while the part makes its premise conditional. Under *A
  tool that reads files or a tree*: a last path component computed two ways, which disagree on
  `/.` and `~/.`.

- **On Linux, OpenCode and oh-my-pi read a `{file:PATH}` provider key from the masked variable that `agentbox` exports, and no frontend reads a key file.** `harness install` writes such a key as `{env:AGENTBOX_KEY_<NAME>}` into OpenCode's `options.apiKey` and as `AGENTBOX_KEY_<NAME>` into oh-my-pi's `apiKey` on Linux, so a command in the box sees only `srt`'s sentinel; a frontend started outside `agentbox` on Linux has no key from a file. `sandbox/policy.toml` gives no frontend a `read_files` entry: on macOS each frontend's `srt` settings let it read the key files that its own providers name, and no other, in place of the three fixed tokens `gwdg-token`, `opendesign-token` and `tokenharbor-token` that both lists held. `agentbox` takes the rest of a key-list line after its first space as the path, so a home directory with a space works. `install` also refuses an `{env:VAR}` key of a variable that the box needs (`PATH`, `HOME`, a `GIT_CONFIG_` variable, a variable that `agentbox` sets or removes, such as `AGENTBOX`, or one that `srt` sets, such as `HTTPS_PROXY`), a `{file:PATH}` whose last component is empty, `.` or `~`, such as `{file:/}` and `{file:/.}`, and a `{file:PATH}` of a chosen frontend that is a directory or a symbolic link to one. K278 names the provider keys too.

- **`check.jl range` gains a blocking `format` stage, and the `static` job of `CI.yml` installs
  JuliaFormatter for it.** Each `.jl` file that a pull request adds or changes must be formatted
  to the repository's `.JuliaFormatter.toml`, so CI enforces what the `pre-commit` hook checks on
  the staged files, also for a commit made without the hooks installed.

- **`skills/build-part/edges.md` adds six numerical edge classes from a metriplectic MHD plan.**
  The new entries cover cancelling squared scales between mobilities and affinities, keeping
  `(mantissa, exponent)` dual intermediates out of plain floats, exponent-balanced `ldexp` splits
  for scaled products, validating computed committed arrays before buffer writes, centring
  high-contrast congruent PCG scaling around `1`, and scaling multi-term inner-product invariant
  checks per pair. `plan-parts` and round-1 critics read this catalogue, so future numerical parts
  decide these edges before the build.

- **`gate.jl` runs each named list on the test files that mirror the files its mutants edit.** The
  step ran `mutate.jl --warm` with no units, so `mutate.jl` took every test file that the diff
  against `origin/main` reaches. In a large package that is dozens of test files, the cold smoke
  mutant passed its time limit, and every named mutant became UNKNOWN: the gate exited 3 with no
  verdict. Now the units are `<path>.jl` for each `src/<path>.jl` of the list where
  `test/<path>.jl` exists. A file with no mirror gets the test files that name a name that the
  file alone defines, through their helpers too; where no test file names one, the test files
  that `run-tests.jl affected` selects for that file alone. A detail line in `gate.md` names the
  file and the rule. Only where neither rule gives a test file does the list keep the default
  units. A new option `--units <unit>`, repeatable, gives the units of every named list. The
  step's numbers in `gate.md` name its units. `gate-test.jl` checks the defined names, the
  mirrored units, both rules for a file with no mirror, the fallback, the override and the
  refusal of a bad `--units`.
- **A cold run of a mutant in `mutate.jl` stops at its first failing test.** It ran every unit
  after the first failure, so a mutant or a smoke mutant that one early test file caught still
  ran into the time limit of 600 s on the files after it and became UNKNOWN. Now the cold runs
  set `JULIA_TEST_FAILFAST`. The verdicts are the same: one failure is CAUGHT, and a SURVIVED
  runs every unit. `pins.jl` still runs every unit, so its output lists every failing test.
  `run-tests-test.jl` checks both.

- **`skills/build-part/edges.md` lists three found-late classes of a launcher that exports keys
  from a list.** Under *A part that predicts what another tool reads or does*: a refusal list of
  reserved variable names narrower than the variables that the launcher and the sandbox set.
  Under *A tool that reads files or a tree*: a list line split at white space whose path holds
  the home directory, and a name derived from an empty last path component. Both critics of a
  sandbox part that masks provider keys found each.

- **On Linux, `agentbox` exports each provider key file as a variable, and srt masks it.**
  `harness install` writes a key list `~/.config/research-harness/sandbox/<frontend>.keys` for
  each chosen frontend, one line `AGENTBOX_KEY_<NAME> <path>` per `{file:}` key of its providers,
  and `agentbox` exports the first line of each listed file in its variable, refusing a path that
  is no regular file, an empty line, white space, a control character and a NUL byte with one
  line on stderr that holds no key. Each frontend's srt file masks these variables and those of
  its `{env:}` keys after the forge tokens, for the hosts of the key's `https://` providers that
  `allowedDomains` covers, else of mode `deny`, and terminates TLS at those hosts. The frontends
  still read their key files, so no provider changes yet. The key list is a snapshot of the
  install: a key file named later reaches no box until the next install. `providers.toml` now
  refuses a `{file:}` path that starts with neither `~/` nor `/` or holds a `..` segment, two
  key files of one frontend whose names give one variable, and an `{env:}` key whose variable
  starts with `AGENTBOX_` or is a forge variable. On macOS the files and the launcher are
  unchanged.

- **`skills/build-part/edges.md` lists four found-late classes of a renderer that masks
  credentials.** Under *A part that predicts what another tool reads or does*: a setting rendered
  from a store at install time for a launcher that reads the live store, and one list of inject
  hosts shared by several credential variables. Under *A tool that reads files or a tree*: a path
  in a one-line message written without `!r`, and a directory path that holds a regular file. The
  critics and the branch verifier of a sandbox masking part found each.

- **On Linux, srt masks the forge tokens that `agentbox` exports, and no frontend reads the token
  store.** Each frontend's srt file leaves `~/.config/research-harness/forge` out of its `own`, so
  it denies the store's reads, and gains `credentials.envVars`: `AGENTBOX_GITHUB_TOKENS` masked for
  `github.com`, `api.github.com` and `uploads.github.com`, `GITLAB_TOKEN` for the store's other
  hosts, and `GIT_CONFIG_VALUE_0` to `_15` for `github.com` and those hosts, each kept only where
  `allowedDomains` covers it, else of mode `deny`; and `network.tlsTerminate`, whose
  `excludeDomains` holds every other allowed host without a port. Inside the box each variable
  holds a sentinel, which srt's proxy swaps for the token only in a request to the variable's
  hosts. `harness install` reads the store's host names from its directories and exits with
  status 2 on a store that it cannot list or a directory name that is no host name in lower case.
  srt also swaps a sentinel in a request body (K278), and Julia's `LibGit2` gets no token in the
  box (K279). On macOS the files are unchanged.

- **`skills/build-part/edges.md` lists three found-late classes of a launcher that reads a store,
  under *A tool that reads files or a tree*.** Shell globs that skip hidden entries under a text
  that claims every entry, a lookup without case that shadows a reserved exact name, and a NUL
  byte that a shell command substitution drops. A critic found each after the first design of a
  sandbox launcher part; the hidden-entry class took two rounds and an arbitrator ruling to close.

- **`agentbox` passes the forge tokens to git and gh as variables.** It exports one entry of
  git's configuration per store file, at most 16: `http.https://<host>/<owner>/.extraHeader`, or
  the host alone for `default.store`, with `Authorization: Basic` and the base64 of the file's
  `<user>:<token>`, each owner's entry before its host's, so git sends an owner's token only to
  that owner's repositories. It exports the `github.com` tokens as `AGENTBOX_GITHUB_TOKENS`,
  `<owner>=<token>` items, and the gh wrapper takes its token from there in place of the store.
  It reads these entries of the store, and no others: each entry at the top of the store, hidden
  ones included, that is a directory or a link to one, and in each such directory whose name is a
  host name in lower case, each entry whose name ends in `.store`, hidden ones included: the
  store files.
  A file, a FIFO or a dangling link at the top of the store, an entry of a host directory whose
  name does not end in `.store`, and the entries of a directory in a host directory are not read
  and get no line. It skips a directory at the top whose name is no host name in lower case, and
  a store file that is no regular file, whose name or first line has another form, or whose token
  holds a character outside `[A-Za-z0-9_.-]`, with one line on stderr that names it. It exports
  these variables before it starts the worktree broker, so the git that the broker runs inherits
  them. On macOS the token store stays readable inside the box.

- **The citation check of `KNOWN_ISSUES.md` skips fenced blocks.** Tool output quoted in an
  entry's evidence stays as the tool printed it, `path:line` included; `rules/known-issues.md`
  says so.

- **A known-issues entry cites a place in the code by its file and an anchor, not by a line.**
  The anchor is a text that occurs exactly once in the file, such as
  `` `hooks/guard/shell.py` `def readings(` ``, so a citation no longer goes stale when lines are
  added above it. The rule `known-issues` defines the form, every citation of the harness's own
  `KNOWN_ISSUES.md` takes it, and the `docs` part of `harness test` fails on an anchor that occurs
  zero times or more than once, on a cited file that git does not track, and on a remaining
  `file:line` citation of a tracked file.

- **`harness install` warns about a key of `[model_overrides]`, `[variants]` or
  `[reasoning_effort]` in `models.toml` that names neither an agent nor a council seat.** OpenCode
  and oh-my-pi each print the warning for their own merged tables. Such a key, for example one
  left behind when a council seat is renamed, was ignored without a word.

- **The deny list that the guards of OpenCode, oh-my-pi and Antigravity share moves from
  `adapters/opencode/plugins/guard-paths.json` to `settings/guard-paths.json`.** It sits beside
  the settings template that `harness permissions` derives it from, and no longer inside one
  adapter that the other two read. Each reader takes the new path: the three adapters, the sandbox
  cases, the hook probe and `harness permissions`. The installed lists keep their paths, and their
  contents do not change: `plugins/guard-paths.json` in OpenCode's configuration directory,
  `extensions/guard-paths.json` in oh-my-pi's agent directory and `config/guard-paths.json` in
  Antigravity's. OpenCode's permission block gets the edit ask
  `{harness}/settings/guard-paths.json`, so OpenCode still asks before an edit of the list, as
  `{harness}/adapters/opencode/**` made it ask at the old path. A change of the list selects the
  three adapters' parts, their probe groups and `sandbox` in `harness test --changed`.

- **`KNOWN_ISSUES.md`: the locations of K83, K95, K103, K104 and K106 point at the code they
  describe.** Each had drifted from its line before the adapter alignment.

- **OpenCode writes one effort per agent, in oh-my-pi's order.** The level is the agent's
  `[variants]` entry, else its `[reasoning_effort]` entry, else its model's `[model_variants]`
  entry; OpenCode writes a level from `[reasoning_effort]` as `reasoningEffort:` and any other as
  `variant:`. Before, an agent with a `[reasoning_effort]` entry on a model with a
  `[model_variants]` entry got both keys, at two levels, and the `[variants]` entry did not win
  over `[reasoning_effort]`. Move a seat whose model has a variant for its level from
  `[reasoning_effort]` to `[variants]`.

- **OpenCode's agent section comes from `adapters/opencode/UNDER-OPENCODE.md`, assembled by the rule that oh-my-pi and Antigravity use.** `frontends.under` writes the "Under OpenCode", "Under oh-my-pi" and "Under Antigravity" sections from each frontend's file, and `frontends.council_rule` gives OpenCode and oh-my-pi the same council rule. The "no sandbox" line now goes to an agent with a shell only, under both frontends: an OpenCode agent without a shell and without another mechanism, such as `changelog-scribe`, gets no section. The Antigravity section parser that repeated oh-my-pi's is gone (K99).
- **oh-my-pi's agents name a Kaimon tool as oh-my-pi does, `mcp__kaimon_<tool>`, in the body.** OpenCode's adapter already wrote `kaimon_<tool>`. The `## mcp` explanation of `UNDER-OMP.md` is gone, and `julia-test-runner`'s body now names `mcp__kaimon_ex`.
- **`harness install` reports an unmanaged OpenCode rule and an unmanaged oh-my-pi extension as EXTRA.** OpenCode's check covered agents, plugins and skills, not `rules/`; oh-my-pi's covered rules, agents and skills, not a `.ts` or `.js` file below `extensions/`, which oh-my-pi loads.
- **oh-my-pi's install warns when the Kaimon token file is missing, as OpenCode's does, and `harness doctor` checks oh-my-pi's overlay.** The warning names the file whose Kaimon entry reads the token, `opencode.jsonc` or `mcp.json`. The doctor line `oh-my-pi overlay` fails when `PI_CONFIG_FILES` does not name `harness.yml`, as `OpenCode directory` fails without OpenCode's directory; it is a SKIP without `omp` and, for an unreadable `.env`, in a session's sandbox.
- **OpenCode's `plugins/env.ts` gets its variables from the settings template at install.** The source names none: `harness install` writes the template's `env`, less `CLAUDE_CODE_*`, into its `const ENV = {};` line, the list that oh-my-pi's `.env` warning uses (`frontends.template_env`). A change of the template no longer needs a matching edit of the plugin.
- **The deltas of OpenCode and oh-my-pi state the same shared topics.** `OPENCODE-DELTA.md` has a Skills section; `OMP-DELTA.md` sends a long run to `julia-test-runner` and forbids an `AGENTS.md` in a directory of the tree, which OpenCode would read in place of its `CLAUDE.md`. OpenCode reads a directory's `CLAUDE.md` itself when an agent reads a file below it, so its delta gets no rule to read one.
- **OpenCode's Kaimon entry has a request timeout of 300 s, as oh-my-pi's `mcp.json` has.** OpenCode's default is 5 s, below Kaimon's move of a slow eval to the background after 150 s.

- **oh-my-pi's guard refuses an in-place shell edit such as `sed -i` or `perl -pi`, as OpenCode's
  does.** `OMP-DELTA.md` tells the model never to use `sed -i`, but only the `bash.patterns` glob
  `sed -i *` and the write check stood in its way, and the write check passes a target in a scratch
  directory, and one outside a git working tree with no source suffix.
- **Under `agentbox`, OpenCode's guard runs the GPU shell check too.** Its shell there has no GPU
  either, so a shell `julia` run that names a GPU package is refused. The reason names the Kaimon
  route in the frontend's own tool form: `kaimon_start_session` and `kaimon_ex` for OpenCode,
  `mcp__kaimon_start_session` and `mcp__kaimon_ex` for oh-my-pi. Claude Code and Antigravity do not
  run the check.
- **oh-my-pi asks for `kill *` and `pkill *`, and for an edit of the harness's `adapters/omp/**`,
  as OpenCode asks for those commands and for `adapters/opencode/**`.** The two commands are
  `prompt` patterns of `harness.yml` after the template's asks, from one list in
  `lib/harness/frontends.py` that both adapters read; the edit is in the `ask` list of
  `guard-paths.json`, which the guard extension turns into a refusal that tells the model to ask
  the user.
- **oh-my-pi's guard reads an optional local path list, `guard-paths.json` in its agent
  directory, as OpenCode's reads the one in `$OPENCODE_CONFIG_DIR`.** The agent directory is
  `$PI_CODING_AGENT_DIR`, else `~/.omp/agent`. The list adds a `deny` and an `allow`; one that is
  present and cannot be used refuses every call.

- **`run-tests.jl select` lists the test files that a diff reaches also where a `Project.toml`
  changed.** It printed only `full suite, Pkg.test()` there, so `mutate.jl` and `pins.jl`, which
  take their default units from the listing, answered "No unit to run.", and the named mutants of
  every part that changes `Project.toml` ran by hand with units typed in. `affected` still runs
  the full suite on such a diff; `select` prints that line and, below it, the files that the
  `src/`, `ext/` and `test/` paths of the diff reach. The new check in `run-tests-test.jl` takes
  the default units of `mutate.jl` on a repository whose diff changes `Project.toml` and a source
  file, and fails before the fix.

- **`harness install` skips an empty settings file in its scan for permission rules outside
  `~/.claude/settings.json`.** On Linux, Claude Code's sandbox puts an empty read-only file at a
  missing `.claude/settings.json` or `.claude/settings.local.json` that it protects while a
  sandboxed command runs, so an install beside a running session warned that each placeholder
  "cannot be read as a settings file". An empty file holds no rule; a file that is not empty and
  not JSON is still a warning.

- **`agentbox omp` reads the three provider tokens below `~/.config/api-keys` that OpenCode reads.** oh-my-pi reads a `{file:PATH}` key of `providers.toml` with `cat` inside the box, so a GWDG, OpenDesign or TokenHarbor model could not authenticate there; `sandbox/policy.toml` now gives `[frontend.omp]` the same `read_files` as `[frontend.opencode]`.

- **OpenCode's `model` and `small_model` come from `models.toml`: the `medium` and the `small`
  model, with `[opencode.models]` over `[models]`.** Before, both were fixed in
  `adapters/opencode/opencode.jsonc` (`opencode-go/deepseek-v4.1-flash` and a local MLX model),
  so an installation without those providers had to edit a file of the repository. oh-my-pi
  already takes its default model from the `medium` tier; both frontends now follow one rule. A
  `models.toml` that maps no `medium` or no `small` model stops `harness install` with exit
  status 2.

- **`agentbox opencode` puts `--standalone` after a subcommand.** OpenCode 2.0.16 refuses the flag
  before a subcommand (`Unrecognized flag: --standalone in command opencode run`), so every
  `agentbox opencode run …` failed, and with it F1 and F4 of `scripts/probe-agentbox.py`. The
  launcher now puts the flag after the first argument where that argument does not start with
  `-`: a subcommand or a directory, which both take it there. With no argument, or a first one
  that starts with `-`, it stays first. A subcommand without the flag, such as `mcp`, fails with
  OpenCode's own error and so does not reach the background service outside srt.

- **On Linux, the broker's session file splits each read path off the write paths below it.**
  srt on Linux binds each `allowRead` path read-only after the `allowWrite` paths, so `~/.local`,
  `~/.cache` and `~/.config` left the frontend's own state below them read-only, and
  `agentbox opencode` stopped with `EROFS` on its log (K230). `worktree.py --listen` now writes
  `<pid>-box.json` with each read path above an existing write path replaced by the entries of
  its directory, split again down to each write path (`box_reads`, `off_writes`); `off_stage`, the
  split of the broker's own profile, is its case of one path. Both leave out each entry that a
  `denyRead` entry inside the split read path covers, such as `~/.claude/backups`, because srt
  binds a read path at or below a denied path back over the deny; a `denyRead` that is no list of
  strings, or a directory of the split that cannot be listed, refuses the broker's start. macOS
  keeps the read list as it is.
  A run where the broker gives no address still uses the frontend's own file, so K230 stays for
  that case.
- **`scripts/probe-agentbox.py` runs on Linux.** There it runs only the frontend probes F1 and
  F4 of each frontend through `agentbox`, the start and the call of Kaimon's `ping`, and refuses
  `--no-model`, which would leave no probe (K229).

- **`edges.md` names two new defect classes for a part that predicts what another tool does.** A
  sandbox profile checked against the rules of one platform only: srt makes a write path below a
  denied read readable on Linux, but on macOS only where a read path lists it, so a split of the
  read paths that held on Linux left a write path unreadable on macOS. And a no-op case whose
  input already holds what the change adds, so a mutant that adds the item wherever it is missing
  passes. The docs page on edges counts 57 entries for a part that predicts what another tool
  reads or does.

- **The worktree broker's profile lists its staging directory among its read paths.** srt on
  macOS reads below a denied path only on the read paths, and gives a write path write but not
  read, so after the split of `~/.local` the boxed `git worktree add` of a create under `agentbox`
  on macOS wrote the worktree's `.git` file and failed with `fatal: not a git repository`. The
  split of each read path above the staging directory now lists the staging directory itself in
  its sorted place. srt on Linux skips a read path at or below a write path, so the entry binds
  nothing read-only there.

- **The worktree broker's profile reads no path above its staging directory.** srt on Linux binds
  each read path read-only over the write paths below it (K230), so `~/.local` in the frontend's
  `filesystem.allowRead` made the staging directory below it read-only, and the boxed `git
  worktree add` of a create under `agentbox` on Linux failed with `Read-only file system`. The broker
  now replaces each such read path, in its place, by the entries of its directory off the staging
  path, sorted by name, down to the staging directory's parent, and refuses an `allowRead` that is
  no list of strings. K230 stays open for the frontends' own write paths below `~/.local`,
  `~/.cache` and `~/.config`.

- **`edges.md` names a new defect class for a removal of one of two routes to one server.** A
  case of the removed route can look covered by a case of the kept route that runs only in-process,
  so the check through a real server goes with the route. The line tells a writer to name, for each
  removed case, the kept case that runs the same request through a real server, and to port the
  case where none does. The docs page on edges counts 90 entries for a migration of tests or of
  text.

- **The worktree broker drops its Unix-socket route; the hook reaches it over TCP alone.**
  `agentbox` starts the broker with `--listen`, so `worktree.py --serve` and the hook's socket
  client served nobody, and every frontend's srt settings let the box connect to the broker's
  directory, where no broker listened. `worktree.py --serve` now exits 1 with the usage line, an
  `AGENTBOX_BROKER` that is a path exits 1 with one line that names the variable and opens no
  connection, and the rendered srt settings hold no `network.allowUnixSockets`. The check that no
  frontend's `allowWrite` reaches the broker's directory, and the template's none reaches
  `~/.local/state`, stays, as `broker_directory_cases`. With the socket route gone, the hook needs
  no Unix socket inside the box, and K228 leaves `KNOWN_ISSUES.md`. The broker's cases in
  `harness test probe:payloads` run over TCP, so a create and a remove through a real broker now
  run in a session's sandbox on Linux too, where the socket cases were skipped.

- **New rule `rules/lean-code.md`, loaded on any `.lean` file.** It points review at statements
  and definitions, which no kernel checks; requires Mathlib's definitions or a proved bridge to
  them; limits finished work to the axioms `propext`, `Classical.choice` and `Quot.sound`; asks for
  a witness that a theorem is not vacuous and a counterexample for a hypothesis the source omits;
  cites manuscripts by label, not line number; and states the `pp` options and lax whitespace that
  keep a `#guard_msgs` snapshot stable. The OpenCode and Antigravity deltas list it.

- **`harness setup` and the setup docs state the Lean 4 steps the user does by hand.** When the
  `lean` component is chosen and `lean_project` is unset or lacks a `lakefile.toml` or
  `lakefile.lean`, `harness setup` emits a *By hand* line naming project creation or cloning,
  `lake exe cache get && lake build`, `lean_project`, and `harness install --apply`.
  `docs/src/setup-reference.md` adds a `Lean and its tools` section (covering `elan`, `lean-cli`
  conflict removal on macOS, `lean-lsp-mcp`, and manual Lake project initialization), and
  `docs/src/setup-macos.md` and `docs/src/setup-linux.md` document the manual Lean steps under
  *By hand*.

- **`dotfiles-merge` checks Touch ID availability before merging when `sk_provider` is
  `/usr/lib/ssh-keychain.dylib`.** On macOS, `/usr/lib/ssh-keychain.dylib` ignores a `NULL` return
  from `SecKeyCreateSignature` and writes an empty `(r=0, s=0)` signature with exit status `0`
  when Touch ID is unavailable (such as in closed clamshell mode) or cancelled. `dotfiles-merge`
  now queries `LocalAuthentication` before fetching or reviewing and stops with the refusal reason
  when Touch ID is unavailable; if `dotfiles_check` still rejects a merge signed through
  `/usr/lib/ssh-keychain.dylib`, it explains the silent empty-signature cause.

- **`julia-critic` gains Kaimon's `ping` (K270).** *A warm session for probes* tells a Julia loop
  agent to call `ping` first and to end the session's use for the round when it times out; the
  critic's tool list lacked the tool, so it could not follow that step.

- **`agentbox` starts the worktree broker in its TCP mode and runs srt with the broker's settings
  file.** srt's seccomp filter on Linux refuses a new Unix socket inside the box, so the hook
  could not reach the broker's socket (K228). `agentbox` now starts `worktree.py --listen
  <dir>/<pid>` in place of `--serve`, waits at most 5 seconds for the address file `<pid>.addr`,
  checks its line `127.0.0.1:<port> <token>`, and exports `AGENTBOX_BROKER` as the address,
  `AGENTBOX_BROKER_TOKEN` as the token and `AGENTBOX_SETTINGS` as `<pid>-box.json`, the
  frontend's settings with the broker's port in its network list. srt runs with
  `AGENTBOX_SETTINGS`, so its proxy lets the box reach the broker. Where the broker gives no such
  line, `agentbox` exports neither broker variable, not even the caller's, runs srt with the
  frontend's own settings file, writes one line on stderr, and starts the frontend all the same.
  The launcher's cases in `harness test sandbox` no longer bind a socket, so they all run in a
  session's sandbox on Linux too, where they were skipped; with the skip, `lib/harness/sandbox.py`
  drops its copy of `unix_bind` and `bind_verdict`, which `hooks/probe.py` keeps (K174).

- **A loop agent starts at most one Kaimon session per round, and probes in fresh processes after
  the first failure answer.** A `ping` or a `start_session` that times out, a call that answers
  "stalled", "disconnected", "No session matched" or `CONNECT_TIMEOUT`, or Kaimon not connected
  ends the session's use for the round, with no second start and no restart. Two critics that
  waited for a second timeout of `start_session` ran for 471 and 91 minutes before they probed in
  fresh processes.
- **Code that loads `PythonCall`, `SymPyPythonCall` or `CondaPkg` stays out of the Kaimon
  session**, because it ends the shared process; such a probe runs in a fresh process.
- **The reports of `julia-builder` and `julia-critic` hold a `Kaimon:` line** after
  `Spec bundle:`: `warm`, `cold` with the answer that ended the session, or `not used`.
- **The guard's refusal of a dead Kaimon key gives both rules**: one start per round for a loop
  agent, from `skills/build-part/evidence.md`, and the rule of two start timeouts for any other
  session, from `instructions/core.md`.

- **`main` passes `harness test` and `ruff check` again.** Two cases of the `setup` part still
  expected the component list without `lean`: the interactive case picks `rtk` as the third
  component, and the Linux PATH line holds `.elan/bin`. The spec-gate and spec-bundle cases of
  `script_cases.py` move into a function of their own, so `selftest` is below the statement limit
  of `PLR0915` after the cases of two branches met in it.

- **Optional `lean` component and `lean-lsp` MCP integration across all four frontends.** Add `lean` to `[setup].components` and optional `lean_project` to the profile (`examples/profile.toml`). `harness setup` installs `elan` (`elan-init` via Homebrew on macOS, upstream installer on Linux) and `lean-lsp-mcp` via `uv tool install`, and `harness doctor` checks both when `lean` is chosen. When `lean` is chosen and `lean_project` is set, `harness install` registers the `lean-lsp` MCP server in Claude Code, `claudex`, Antigravity, OpenCode and oh-my-pi, and `settings/settings.proposal.json` allows the 22 `mcp__lean-lsp__*` tools (rendered as `mcp(lean-lsp/*)` in Antigravity).

- **A run that one Bash call does not end goes to the dispatcher, from the builders and the
  critics.** Each loop agent's call-limit paragraph sends a test file, a mutant list, a selftest
  or a listing that one call under `timeout -k 10 160` does not end to *Left for the dispatcher*,
  whole, with its exact command, and runs it no second time in the round; a longer run splits at
  most by test file. The builders' template line names both cases: a run longer than 5 minutes in
  all and a run that one call does not end. `julia-critic`, `python-critic` and `part-critic` gain
  a block `### Left for the dispatcher`, one row per run with the clause or mutant it decides and
  the result that the verdict assumes; a PASS with rows holds on the condition of its rows.
  `build-part` runs each critic's rows after the critics return, in a context with no call limit:
  a result other than the expected one is a blocking defect of the round, and a row with no
  verdict is never a pass, as a gate exit of 3 is not. `build-reviewed` does the same for the
  `part-critic`'s rows, and `evidence.md` says that the critic runs its mutant list once. A case of
  `harness test script_cases` checks the route in the six agents and the two skills, and the
  agents page of the docs names it for `julia-builder` and `julia-critic`. The case's gaps are
  K268 and K269.

- **A builder writes its scratch files below `$TMPDIR/builder/<worktree name>/`, and edits
  `CHANGELOG.md` itself.** The Write tool of a worktree-isolated agent refuses a path below
  `~/Research/.scratch/` outside its worktree and accepts `$TMPDIR`, so the first builder of a part
  could not write its mutant lists or its pull-request body to `~/Research/.scratch/builder/`.
  `julia-builder`, `python-builder`, `part-builder`, `build-part` and `evidence.md` name the new
  directory; `evidence.md` tells the builder to read `$TMPDIR` once with `printf`, write absolute
  paths, and stop when `$TMPDIR` is empty. The critic's directory stays
  `~/Research/.scratch/critic/`. `julia-surgical-fix` no longer forbids an edit of `CHANGELOG.md`,
  which `julia-builder` asks for, and both branch verifiers and `julia-pr-shepherd` name
  `changelog-scribe` as the agent that drafts an entry, not as the owner of the file. A case of
  `harness test script_cases` reports each file below `agents/`, `skills/` and `instructions/`
  that names `.scratch/builder/` or calls `changelog-scribe` the owner of `CHANGELOG.md` with a
  "which owns" clause.

- **The copies of a tree leave out every name that the sandbox denies to read.** `copy_command`
  of `scripts/run-tests.jl`, through which `mutate.jl` and `pins.jl` copy, and the critic's copy in
  *A warm session for probes* of `skills/build-part/evidence.md` exclude `.env`, `.env.*`,
  `secrets`, `*.pem`, `*.key`, `id_rsa*` and `id_ed25519*` at any depth and in any case of their
  letters. A worktree that holds such a file, such as a `.pem` certificate below
  `docs/.CondaPkg/`, no longer stops the copy with rsync's exit 23. A new case of
  `harness test script_cases` maps each `Read(**/…)` entry of `settings/settings.proposal.json` to
  its name and fails when either copy holds a file of that name in lower or upper case.

- **`skills/build-part/edges.md` names three classes that the critics of a solver port found
  late.** Under *A numerical method*: a measurement that reads a solver's state after a driver such
  as `integrate` returns, which sees a state the driver has advanced; record it inside the solve
  through a callback. Under *A migration of tests or of text*: a floor raise that makes a
  `KNOWN_ISSUES.md` entry of kind `upstream` false, and a docstring edit that moves every
  `file:line` citation below it. The docs page on edges counts 87 entries for a numerical method
  and 89 for a migration of tests or of text.

- **The ruleset `main` of `harness ci-protection` blocks a merge while a review thread is
  unresolved.** It gains the rule `pull_request` with `required_review_thread_resolution` and no
  approving review, in every package, experiment and the Harness. The rule that each CodeRabbit
  comment has an answer before the merge held for 25 of the 39 loop pull requests that CodeRabbit
  reviewed in two weeks: all 14 others merged on GitHub, where no agent check runs. `build-part`
  step 7 and `julia-pr-shepherd` resolve each thread that they answer, with `resolveReviewThread`,
  which the guard passes. Run `harness ci-protection --apply` to write the rule. Your admin bypass
  stays.

- **`edges.md` names an outcome class outside the decided set that no record names.** A builder
  counts every outcome class of a run against the classes that the spec decides and records each
  class outside them before round 1, so an unrecorded failure class cannot pass the critic.
- **`edges.md` names a branch verifier that rewrites wording the spec decides verbatim.** Its
  caller passes the decided phrases to the verifier as fixed text and runs the clause's grep
  again after the verifier, so a *Done when* clause does not fail at the finish.

- **The guard refuses a `git commit` that skips its hooks, on every frontend.** `--no-verify`,
  its prefixes from `--no-veri`, `-n` in a cluster such as `-an`, and a `-c core.hooksPath` before
  the subcommand all count. A `git push --no-verify` passes only when every commit that it adds
  to a destination branch, counted against the remote-tracking ref of that branch, changes
  `.githooks/`, `.github/` and `codecov.yml` alone, so the suite that the pre-push hook skips
  cannot miss a source change. A push to a branch with no remote-tracking ref is denied, and so is
  one whose destination a `-c`, `GIT_DIR` or the push configuration can move, and the refspec `:`.
- **The `gh pr create` check reads the body of the pull request.** It denies a body, from
  `--body` or the file of `--body-file`, that holds a local path or a closing keyword before an
  issue, unless a marker line of the body allows that kind; a body file that it cannot read is
  denied too.
- **Two ast-grep rules of severity error: `test-wall-clock` and `abstract-field`.** The first
  finds a `@test` that reads the clock, the second a field of a `struct` in `src/` or `ext/` whose
  type is abstract, such as `Any`, `Vector` or `AbstractArray{<:Real}`; `Union{Nothing, X}` passes.
- **`githooks/check.jl` holds the checks that read a diff, and a new CI job `static` runs it on
  each pull request.** Its stage `changelog` requires a CHANGELOG entry, a fragment or the trailer
  `Changelog: none` for a change of `src/`, `ext/` or `Project.toml` outside `[compat]`; its stage
  `tense` finds an added line of a comment, a docstring or a docs page that dates the text. The
  pre-commit hook runs the tense stage on the staged diff, as a warning. `harness githooks --apply`
  and `harness workflows --apply` install the file and the job.

- **The code-quality rules that only Claude Code's memory held reach every frontend.**
  `rules/julia-tests.md` states that no test passes or fails on wall-clock time, that a training
  outcome is a script and not a test, and that no check pins an exact floating-point value.
  `rules/julia-code.md` states that a seeded draw, in `src/` and in a test, is untyped and rounds
  on assignment, and that every struct field is concretely typed through a type parameter, with
  `concrete-fields.jl` as the check and the `eltype(ST)` trap. `julia-critic`
  and `julia-pr-reviewer` judge these as defects, and the three critics treat a removed exact pin
  as no defect.
- **Contradictions between instruction layers are settled.** `instructions/core.md` fixes a small
  pre-existing bug next to the diff in the same change, and sends a larger one to
  `KNOWN_ISSUES.md` or its own PR; an agent whose definition sets a narrower scope keeps it, so a
  loop builder records each pre-existing defect and a branch verifier reports it. The
  `julia-surgical-fix` skill, its docs page and
  `julia-pr-reviewer` state the same exception. `rules/instruction-files.md` asks for precise, professional
  English with the discipline of ASD-STE100. `rules/generated-hooks-and-workflows.md` sends a hook
  or workflow change through a `changelog.d/` fragment and a pull request.
- **The Antigravity budget case counts what Antigravity loads always**: the global file and the
  always-on rules, as the install's own check does. It counted the glob rules too, which load only
  for a matching file, so the rules of this change took its sum past the budget while the
  always-on set stays far below it.

- **`skills/build-part/edges.md` adds six numerical edge classes from a spline-MHD plan.** Three
  cover precision and forwarding: unpromoted coordinate or derivative-order wrappers, `Float32` SPD
  sums cast for CHOLMOD, and `float(V)` integer inputs into `BigFloat` outputs. Three cover
  discretisation and test design: zero-mean gauge ratios on cancellation noise, square or
  one-coordinate affine-map tests, and Gibbs undershoot in `L²` B-spline projections. `plan-parts`
  and round-1 critics read this catalogue, so future numerical parts decide these edges before the
  build.

- **The dispatcher of `build-part` runs `gate.jl --named <list> --no-sweep` beside each critic
  round of a Julia part.** The gate's exit status is the verdict on the named mutants, in place of
  the builder's *Mutants* table, and a failed step goes to the fix builder as a blocking defect.
  The builder writes its named mutants to `named.toml` in its scratch directory, where the gate
  finds them.
- **The verifier of the repository runs before the round-1 critics of a `build` part, not only
  at the finish.** The dispatcher commits its fixes and sends the builder each finding that it
  leaves. A quarter of the `build` input of 2026-11-22 to 2026-12-06 went into rounds after a
  PASS, and several of their defects dated from the first design.
- **A fix-round builder re-runs the reproducers of every earlier critic round and runs the
  mutants of its fix diff before it returns.** `julia-builder`, `python-builder` and
  `part-builder` list both, in *Mutants* and in a new *Reproducers* table, and the dispatcher
  passes the reproducer directories of every earlier round. A fix that brings back an earlier
  defect fails in the builder's round, not in the next critic's.
- **A ruling of the arbitrator or a decision of the advisor that prescribes a formula or a
  scaling names a probe that runs it at the extremes of its domain.** It extends the rule that a
  ruling which adds a branch names the test that catches the branch's removal. Three of the ten
  fix regressions of the audit of 2026-12-06 came from fixes that an arbitrator prescribed.
- **`edges.md` opens with two classes that every part whose code takes numbers decides at plan
  time.** They are element types that are not concrete (an abstract `T`, `Integer`, `Bool`), and
  non-finite, empty or extreme-scale inputs, with overflow in products and norms. `plan-parts`
  names them for *Decided at the edges*. Six loops of the audit came from edges decided late, most
  of them in these two classes.

- **The `julia-update` job and the Kaimon server read `forge.gitconfig` on macOS.** `~/.gitconfig`
  includes it, and git and LibGit2 stop when they cannot read an included file, so every Pkg step
  of the nightly that used git failed under the job's Seatbelt profile with `could not open ...
  forge.gitconfig: Operation not permitted`; a Kaimon app installed from a git branch then got no
  update at all. A git call in a Kaimon session met the same profile rule. Both profiles now allow
  that one file; the token store `~/.config/research-harness/forge` stays closed.

- **Kaimon makes a slow `ex` call a background job after 150 s, below Antigravity's MCP deadline.**
  Antigravity ends an MCP tool call after 180 s with no result and no job id. With a promote time
  of 240 s, every `ex` call that ran between 180 s and 240 s failed in Antigravity: 704 of its 723
  Kaimon timeouts from 2026-11-07 to 2026-12-05. `KAIMON_GATE_PROMOTE_AFTER` is now 150 in
  `kaimon.plist` and `kaimon.service`; the docs, `ANTIGRAVITY-DELTA.md` and the `build-part`
  evidence page state the new value, and a case of the Antigravity adapter keeps it below 180 s.

- **Each instruction file of more than 100 lines opens with a contents list.** The global
  `CLAUDE.md`, the rules `instruction-files.md` and `julia-code.md`, 15 agents and three skill
  pages gain a `**Contents**` block of links to their `##` headings, in the form of
  `julia-release` and `build-part`, so a reader jumps to a section instead of scrolling. The line
  references of `docs/figures/` and `KNOWN_ISSUES.md` into those files follow the shift. The three
  frontend deltas stay without one, because a block takes each over the 5,632-byte budget of a
  delta, and so does `instructions/core.md`, because a block takes the instruction files and rules
  that Antigravity installs over their 80,000-byte budget. `rules/julia-tests.md` and
  `KNOWN_ISSUES.md` have no `##` headings to list.

- **A new known-issues ID follows the highest ID that `KNOWN_ISSUES.md` has ever held.** The rule
  said "the highest `K<n>` in the file", so the ID of a removed last entry went to the next new
  entry, and two CHANGELOG lines then named one ID for two issues. The rule gives the
  `git log -p` command that finds the highest ID in the file's history.

- **A chain of `cd` or `pushd` into distinct names costs the guard a time linear in its length
  (K259).** The rm check compared two directories of the same depth by the full text of each
  path, and the git checks built the text of the directory again after each move, so a chain of
  `cd d0; cd d1; …` took a time quadratic in its length: 5,000 `cd`s took 2.5 s in the rm check
  alone, and 1 MiB of `pushd d0; pushd d1; …` gave no answer in 45 s. `Place.same` now reads the
  names of two paths from the last one up, and the git checks join the moves since the last
  `git` call in one step. The full guard takes about 2 s for 1 MiB of such a chain. A chain with
  a `git` call or a file write after each `cd` still takes a time quadratic in its length (K266,
  K267).

- **Removed the stale `parse-error` paragraph from `githooks/pre-commit.jl`'s `lint` docstring.**
  `fatou 0.28.0` no longer reports false `parse-error` findings on `(@allocated for ... end)` or
  multiline `const` assignments; Stage 2 stays advisory for the remaining `unused-import` and
  `docstring-argument-mismatch` false positives and the 60 s time-box.

- **The git checks and the sandbox check read the leading assignments of a part once (K264).**
  The git checks found the command word of the part again for each `git` call whose repository
  they cannot know, and the sandbox check copied the rest of the part for each leading
  assignment, so a part of many assignments `X=1` and many `git -C $x` calls took a time
  quadratic in its size: 9.4 s for 128 KiB in each git check alone, past the 5 s timeout of the
  guard hook, and 1 MiB gave no answer in 45 s. The full guard now takes about 1 s for 1 MiB.

- **`edges.md` names a source change whose old meaning a docs test asserts.** Where a diff changes
  a function that a docs generator or a test under `docs/` calls, a builder runs the docs build,
  its tests included, on the head before the critic, so a green suite cannot hide a red docs run.

- **The worktree broker has a TCP mode, which the hook reaches through srt's proxy.** On Linux,
  srt's seccomp filter refuses a new Unix socket inside the box, so the worktree hook could not
  reach the broker's socket under `agentbox` (K228). `worktree.py --listen <base> --parent <pid>
  --settings <file>` binds `127.0.0.1` at a port that the system picks, makes a token of 32 random
  bytes, and writes `<base>-box.json`, the srt settings with `127.0.0.1:<port>` added to
  `network.allowedDomains`, and `<base>.addr`, the line `127.0.0.1:<port> <token>`, both with mode
  600. It answers only a request whose `broker_token` is its token. Where `AGENTBOX_BROKER` is
  `127.0.0.1:<port>`, the hook opens a `CONNECT` tunnel through the proxy of `HTTP_PROXY`, else
  `http_proxy`, with the URL's credential, and sends the token of `AGENTBOX_BROKER_TOKEN`; a proxy
  that refuses the tunnel fails the hook with a line that quotes its status. The socket route
  stays, and `agentbox` does not start the TCP mode yet.

- **The push-delete check reads the refspecs of all the `git` calls of one part in one pass
  (K263).** It read the rest of the part again for each `git` call whose subcommand it cannot
  know, so `"git $x a: "` repeated to 64 KiB took 12.6 s in the check alone, past the 5 s timeout
  of the guard hook, and 1 MiB did not finish in 60 s. It now takes 0.05 s for 64 KiB, and the
  full guard takes about 1.3 s for 1 MiB.
- **The probe's cases of 1 MiB commands are the group `mib`, the part `probe:mib` of
  `harness test`.** They were part of `probe:commands`, which on a slow CI runner then ran past
  the 300 s limit of a part.

- **`harness wiki-lint` skips a prose tree that is not cloned.** Without a tree named, the lint
  stopped with `no such vault: Library` on a machine without `~/Research/Library`, so the wiki-lint
  pre-commit hook refused every commit in `Knowledge`, `Environment` and `Tasks` there. It now lints
  the trees of the four that are cloned and names the others in a line before the totals,
  `not cloned, so not linted: Library.`. A tree that is named must still exist, and a root with none
  of the four is an error.

- **The keyword pre-filter of every check decodes an ANSI-C quote that up to three levels of
  quotes or backslashes hide in the command text (K262).**
  `bash -c "bash -c \"\\\$'\\\\x72m' -rf ~/Research\""`, `eval "eval \"…\""`, `sh -c 'eval "…"'`
  and `trap "bash -c \"…\"" EXIT` passed the rm check of every frontend, because the pre-filter
  removed only one level of quotes before it decoded `$'…'`. It now reads the words as the shell
  reads them again at each level, as each shell that runs a script inside a script does; these
  commands are now refused.

- **The Kaimon check accepts a live session in another PID namespace.** Under `agentbox` on Linux
  the guard runs in srt's PID namespace, and `os.kill` on a gate's `pid` found no process, so the
  check refused the key of every live session. When the gate file's `machine` names a PID namespace
  that is not the guard's own, the check now takes the session as live while its file changed within
  the last 60 seconds; Kaimon writes the file again at each pong, every 5 seconds. A gate in the
  guard's own namespace keeps the `pid` test.

- **`latex-revision` describes authored change markings.** `\chg`, `\added`, `\cmt`, `\chgdisplay`, `\chgmath` and `chgblock` take their author as the first argument: a human's initials, or for an agent an emoji of its own, 🦀 for Claude and 🤖 for an agent without one. The skill drops the pass colours, `\fixed`, `\rev`, `\chgnote`, `\chgmathtag` and the numbered `\chgtag`, and the preamble blocks that defined them; a document that needs numbers fills the hook `\chgmarkhook`. Only a human accepts a change, so an agent strips a marking only on that human's explicit instruction.

- **The keyword pre-filter of every check decodes an ANSI-C quote that one level of quotes or
  backslashes hides in the command text (K260).** `bash -c "\$'\\x72m' -rf ~/Research"`,
  `bash -c '$'"'"'\x72m'"'"' -rf ~/Research'` and `eval "\$'\\162m' -rf ~/Research"` passed the
  rm check of every frontend, because the pre-filter decoded only the `$'…'` of the text as
  written, where the `$'` is escaped or quoted. It now also decodes the words as the shell reads
  them, which hold the script that `bash -c` or `eval` runs; these commands are now refused.

- **`dispatch-delta.jl --api` no longer counts a constructor on a type variable of an internal
  type as API (K255).** For `(::Type{<:A})(x)` or `(::Type{T})(x) where T<:A`, `generic_module`
  now gives the module of the bound `A`, not `Core`, and `public_generic` reads the bound too: the
  method is API where `A` is a public name, and a change to it on an internal type no longer gives
  a `FAIL: removed method`. A type variable bounded by `Any` or by a union still names `Core`.

- **`dispatch-delta.jl --api` no longer counts the field constructor of an internal parametric
  struct as API.** The signature of such a constructor, `Tuple{Type{P{T, …}} where {T, …}, …}`,
  gives its generic a `UnionAll` function type, which `generic_module` did not unwrap: the method
  read as one of an external generic, which is always API, and a new field gave a
  `FAIL: removed method`. The constructor of an exported or `public` parametric struct stays API.
  The rsync failure of `mutate.jl`, `pins.jl` and `run-tests.jl` under `~/Research/.scratch` does
  not reproduce and is recorded as K254.

- **The rm check reads a command substitution inside double quotes, in an expanded heredoc and in
  the script of `sh -c`, `eval` or `trap` (K252, K256).** `echo "$(rm -rf ~/Research)"`,
  ``x="`rm -rf ~/Research`"``, `sh -c 'echo "$(rm -rf ~/Research)"'` and a heredoc whose
  delimiter holds no quote with `$(rm -rf ~/Research)` in its body passed the guard of every
  frontend; they are now refused. The check reads the body of each substitution, quoted or not, in
  every directory that a part of the command reaches, so `echo "$(rm -rf build)"; cd ~` and
  `echo $(rm -rf build); cd ~` are refused too. It reads such bodies up to 256 KiB for a call, and
  asks past that.
- **The keyword pre-filter of every check decodes nested ANSI-C quotes, up to three levels
  (K257).** `bash -c $'echo "$($\'\\x72m\' -rf ~/Research)"'` passed the rm check of every
  frontend, because the pre-filter decoded only the outer `$'…'` and found no `rm`. It is now
  refused.
- **The path list reads an entry of the directory stack, `~N`, `~+N` or `~-N`, as a directory that
  it cannot know (K253).** In Antigravity, oh-my-pi and OpenCode, `cd <dir>; cat ~0/serv*` passed
  beside a `server.key` in `<dir>`; such a glob now gets the full test.

- **The guard reads the script of a `trap` as a script in all its checks, and the path list reads
  a leading `~+` as `$PWD` and `~-` as `$OLDPWD` (K246, K251).** The guard of Claude Code passed
  `trap 'rm -rf ~/Research' EXIT`, which removes `~/Research` when the shell exits; the rm check
  and the other checks now read the script of a `trap`, after its options, as they read the script
  of `sh -c` and `eval`, so it is refused. `trap - EXIT` and `trap EXIT` hold no script. In
  Antigravity, oh-my-pi and OpenCode, `cd <dir>; cat ~+/serv*` and `cd <dir>; cd /; cat ~-/serv*`
  passed beside a `server.key` in `<dir>`; such a glob now gets the full test.

- **The path list now gives the full test to a variable in a glob name, reads the patterns of
  `tree -P` and `find -regex`, follows a `HOME` that the command sets, and resolves no variable in
  a loop or a function with an opaque part (K244, K247, K249, K250).** In Antigravity, oh-my-pi and
  OpenCode, `cat serv*$x`, `tree -P 'serv*' <dir>`, `find <dir> -regex '.*serv.*'`,
  `HOME=<dir>; cat ~/serv*` and `for i in 1 2; do rg -g 'serv*' x $D; eval "$X"; done` passed
  beside a `server.key`. A `$NAME` in a glob part now gets the full test, unless it stands only
  inside single quotes in a command with no other quoting, as in
  `sed -n '/\[compat\]/,$p' Project.toml`, which still passes. Each
  alternative of a `tree -P` is matched against the names below its directories, and a `-regex`
  or `-iregex` of `find` as a pattern that matches every path. In a command that can set `HOME`,
  by an assignment, `read` or `export` of `HOME`, or by a part that can set a variable that the
  check does not read, such as `eval`, `source` or `.`, a leading `~` or `$HOME` of a glob
  takes the value that the command assigns, else the full test, and a `cd` to the home is a move
  that the check cannot place; after such a move, a glob with a literal character keeps the
  anchored test, as after `cd "$X"` (K248, K249). In a command with an opaque part and a loop or a
  function, no variable is resolved in any part.

- **`mutate.jl` compiles each copy of the package into a depot of its own, so parallel runs no
  longer invent kills.** With `--warm --jobs <n>`, the cold runs, the workers and the coverage runs
  of copies of one package compiled into one cache directory of the shared depot, where Julia keeps
  10 files per package and evicts the oldest at each compile. Julia's search of that directory
  lists the files, then opens each one without the precompile lock, so a file that another run had
  just evicted ended the run in `TestEnv.activate` with a `SystemError`. `run-tests.jl` exited 1,
  and `mutate.jl` called the mutant CAUGHT: the intermittent failure of "the warm mode gives the
  cold verdicts, in one process" in CI, where a survivor read as CAUGHT with two workers. Each
  process that loads a copy now has the copy's own depot first in `JULIA_DEPOT_PATH`, removed with
  the copy; the dependencies still load from the shared depot, and a sweep no longer evicts the
  user's own cache files of the package.
- **The Claude Code instructions say to end both strings of an `Edit` on a character that is not
  a space.** An edit whose strings end in a space can write the text without that space.
- **`changelog.d/README.md` says a fragment holds one bullet or more**, as `harness changelog
  --check` accepts.

- **`edges.md` names a measurement column that reads a field the code under test never fills.**
  A builder runs each column on a case where the value is known to be nonzero before it goes into
  a table, so a column that reads zero everywhere cannot carry a finding.

- **The path list now lists what `find`, `rg`, `grep` and `fd` match themselves, gives the full
  test to a glob below a directory that it cannot place or list, bounds the textual test of a call,
  reads the files that a startup file sources and the script of a `trap` (K236, K241, K242,
  K243).** In Antigravity, oh-my-pi and OpenCode, `find <dir> -name 'serv*'`,
  `rg -g 'serv*' x <dir>`, `grep -r --include='serv*' x <dir>`, `fd serv <dir>` and `cat $D/serv*`
  passed beside a `server.key`. The pattern of `find` (`-name`, `-iname`, `-path`, `-wholename`),
  `rg` (`-g`, `--glob`, `--iglob`), `grep` (`--include`) and `fd` is now matched as that program
  matches it against the paths below its start directories, links followed and hidden names
  included, at most 50000 entries for one pattern and 200000 for all the patterns of a call, so
  that `rg x <tree> -g q0.py … -g q499.py` over 48000 files takes 0.2 s, not 15 s; a glob word's variable is resolved from a literal assignment
  earlier in the command, as in `D=hooks; ls $D/*.py`, or, for a name that the command does not
  assign, from the guard's environment, but none after a part that runs `eval`, `source` or `.`;
  and a glob whose directory holds a `$` that is left, or
  passes the cap of its listing, gets the full test.
  A directory that does not exist gives no path, so `ls src/*.jl` still passes there, and a glob of
  wildcards alone below it gets the full test, as after an earlier part that can write.
  `find . -name '*'` now passes in a directory with no denied name. The full test also refuses
  `cat $UNSET/*.py` and `find ~/Research -name '*.py'` (K245). A glob word whose glob part is
  longer than 16 KiB, or past 64 KiB of glob parts in the call, is now refused: `cat */a/a/…`
  took 1.6 s at 32 KiB and 55 s at 1 MiB, and is now refused in 0.02 s and 0.36 s, `cat [/[/…`
  took 1.6 s and 51 s and is refused in 0.01 s and 0.26 s, and the textual test reads each pair
  of character tests once, so a glob part of 16 KiB takes 0.2 s in place of 0.8 s. A `source` or
  `.` of `$BASH_ENV`, `~/.zshenv` or `$ZDOTDIR/.zshenv` is followed to a depth of four files, a
  path that the check cannot place counts as a dot option, and rustup's `. "$HOME/.cargo/env"` is
  read. The script of
  a `trap` is read as a command: `trap "cat ~/.netrc" EXIT` and `trap "cat *" EXIT; cp -r <dir>/. .`
  are refused, Antigravity's Bash rules read it too, and a `trap` whose script cannot write no
  longer counts as a part that can write. `diff -r`, `diff --recursive` and `git diff --no-index`
  now read below their paths. A variable in the glob name (K244), the other checks of the guard
  (K246), the patterns of other programs, such as `tree -P` (K247), and a glob with a literal
  character after an earlier part that can write (K248) remain open.

- **The path list now refuses a glob of wildcards alone whose expansion it cannot list, and reads
  zsh's `^` negation, the dot options that the shell gets before the command, and a long glob word
  within the hook's time limit (K237, K238, K239, and part of K236).** In Antigravity, oh-my-pi and
  OpenCode, `cd "$X" && cat *`, `cat *` in a missing directory, `$(printf c)d <dir> && cat *`,
  `source x.sh && cat *` and `cp -r <dir>/. . && cat *` passed, though the shell can read a
  `server.key` in each. Where the listing does not settle the expansion of a glob of wildcards
  alone, as `*` or `[a-z]*`, after a variable, an unplaced `cd`, a part whose command word is a
  substitution or a variable or that sources a file, an earlier part that can write, including a
  part with a command substitution in double quotes, one that sets `GIT_EXTERNAL_DIFF` or a
  `GIT_CONFIG` variable, and a part later in the same loop, or in a quoted glob that a program
  matches itself, the glob is now refused when it and a rule can match one name at all; `ls *`,
  `cat *.py`, `find . -name '*.py'`, `rg -g '*.md' x`, `cd sub && ls *` and
  `for f in *; do cp "$f" ../out/; done` still pass. This also refuses
  `npm run build && ls dist/*`, `git add x && ls *`, `echo "$(date)"; ls *`, `rm -rf build/*`
  where `build` does not exist, and `echo '*'`, beside a rule such as `**/*.key`; `cat $D/serv*`
  and `find <dir> -name 'serv*'` still pass (K236). `setopt extendedglob; cat ^a.py` and
  `cat s^x` passed beside a `server.key`; a name with a `^` outside quotes and outside a bracket
  expression is now also checked cut at that `^` and ended with a `*`, so `HEAD^` and `a^b` are
  checked as `HEAD*` and `a*`, while `grep '^foo'` stays literal. `cat *v` passed beside a
  `.env` when the frontend's shell let a wildcard match a leading dot before the command; both
  tests now also read `GLOBIGNORE` in the guard's environment, the files `$BASH_ENV`,
  `/etc/zshenv`, `~/.zshenv` and `$ZDOTDIR/.zshenv`, where a file that the guard cannot read counts
  as one that sets the option, zsh's `set -4`, and `GLOB_DOTS` in any case and with any
  underscores, quotes or backslashes, as `setopt 'glob'dots`, so `shopt -s dotglob; cat *v` is refused in a missing directory too. A glob word of
  `$[` again and again took 2.4 s at 32 KiB and more than 170 s at 1 MiB; both tests now read a
  run of `*` as one, a glob name whose shortest match is longer than 255 characters needs no test,
  and a glob name that can match a name and is longer than 4096 characters refuses its word, so
  the path list refuses that word in 0.42 s at 1 MiB.

- **`harness test docs` runs the docs workflow's build and check.** A line of `adapters.md` that
  started with `<hook>` inside a code span, and a first use of "worktree" on `setup-reference.md`
  with no link to the glossary, passed every Markdown check of `harness test`, and the docs
  workflow failed on `main`: the Vue compiler of VitePress reads the line as an open tag, and
  `docs:check` requires the link. Both are fixed, and the docs part now runs `npm run docs:build`
  and `npm run docs:check` and fails with their message. Where npm or `docs/node_modules/` is
  missing, the case prints a `skip` line that names `npm ci --prefix docs`.

- **The path list now refuses a denied path that a brace expansion, a zsh pattern, a quoted command
  substitution, a parameter expansion or a glob reaches (K231, K232, K233, K234, K235).** In
  Antigravity, oh-my-pi and OpenCode, `cat {x,.env}`, `cat .e{n,}v`, `cat .env~x`, `cat .en(v|)`,
  `echo "$(cat .env)"`, ``rsync --exclude=`cat .env` a b``, `cat ${x:-.env}`, `cat .e*` and
  `cat .en?` passed, though the shell reads `.env` in each, and so did `cat *` and `cat serv*` beside
  a `server.key`. A word is now checked with each item of its brace expansion, nested braces and
  sequences included, and of its zsh and `extglob` groups, with a `*` for an `extglob` group that
  repeats or negates and for zsh's `a#`, so that `cat .e!(x)v` and `cat .e#nv` are refused too,
  each also cut at a `~` after its first character, and with each parameter expansion
  `${x<op>word}` of the operators `:-`, `-`, `:=`, `=`, `:+`, `+`, `:?` and `?` replaced by its
  word; the text of each `$(…)` and backquote, also inside double quotes, in a here-string and in a
  heredoc whose delimiter holds no quote, and the script of each `sh -c` and `eval`, is read as a
  command of its own, and a `<<` inside `((…))`, `$((…))` or `$[…]` opens no heredoc. A glob is
  refused when it can match a denied name with one of its literal characters at a literal
  character of the rule, in any directory, so also when a program matches it itself, as in
  `find <dir> -name '.e*'`. It is also expanded against the file system, in the working directory
  and in each directory that a `cd` of the command names, by listing directories only, and each
  path that it gives meets the list, so `cat *` is refused beside a `server.key`; the listing adds
  refusals and removes none (K236 names what it cannot list). A word whose
  expansion is too large is checked as a path that the call reads below, and as globs that match
  each of its items, so `cat {.env,{1..300}}` is refused beside a `.env`. `ls *`, `cat *.py`,
  `rm -rf build/*`, `echo {a,b}`, `echo '$(cat .env)'`, `rsync --exclude={.git,.env}`,
  `for i in {1..1000}` and `echo {a..z}{a..z}` still pass the path list. A line of 200
  glob words takes under 50 ms, as the textual test of a glob is cached per rule and directory
  (K239 names a long glob word).

- **`skills/build-part/edges.md` names a keyword guard written with `==` as an edge class.** For
  `missing`, `x == DEFAULT || throw(…)` raises a `TypeError` in place of the guard's
  `ArgumentError`; the remedy compares with `isequal` and tests `missing` and `nothing`. The docs
  page on edges counts 45 entries for a type or an interface.

- **The path list no longer refuses an exclusion pattern such as `.env` or an awk pattern in Antigravity.**
  It read every word of a command as a path, so `rsync … --exclude=.env …` matched `**/.env` and was
  refused, 17 times in two days of critic runs; a word `--exclude=<pattern>` or
  `--exclude-dir=<pattern>` before a `--`, in a part that `rsync`, `tar`, `grep` or `du` runs, is
  now checked with each item of its expansion, each also cut at its first `#`, where a pattern of
  zsh's `extendedglob` ends, as the file `./--exclude=<pattern>` that an option before it could
  open, and not by its parts, in every frontend. The bare form `--exclude <pattern>` stays
  a word, since a bare `--exclude` can be the argument of the option before it.
  Antigravity's table cut a glob word such as awk's `/^## \[Unreleased\]/` to `/` and refused it as a
  read below `/`; it now reads a glob as oh-my-pi's table does, by the names that its glob segment
  matches.

- **Antigravity makes a worktree and merges in one with no prompt.** The guard lifted the worktree
  hook line `/usr/bin/env -i [-C <repo>] … worktree.py add|remove <word>` out of the sandbox, but
  no grant matched it, so the app asked the user for each worktree; the adapter now renders one
  `command(regex:…)` allow rule for exactly that line, and a probe case holds the rule to the
  lines that the guard lifts. The rm check read `git -C <worktree> merge …`, the only form in which
  Antigravity lifts a git in another directory, as a merge aimed at another repository and asked; it now reads each `-C` as a
  `cd`, so a merge or a `git rm` in a worktree passes in either form, in every frontend.

- **`agentbox omp` starts on Linux where oh-my-pi has no settings file yet.** srt mounts
  `/dev/null` on the missing `~/.omp/agent/config.yml`, which its settings deny to writes, and
  oh-my-pi stopped with `EACCES` on it. With `omp` chosen, `harness setup` on Linux creates the
  file as `{}`, which holds no setting, and `harness doctor` reports a missing one (K226).
- **`agentbox` finds OpenCode's program in `~/.opencode/bin`.** The read limit of the srt settings
  hid the directory where OpenCode's installer puts it on Linux, so srt found no program. K230
  records that srt still mounts `~/.local` read-only over OpenCode's data directory on Linux, so
  `agentbox opencode` stops there, and that the caches of Claude Code and RTK are read-only.

- **On Linux, every frontend under `agentbox` reaches Kaimon (K227).** srt runs the frontend in a
  network namespace of its own, where nothing listened on `127.0.0.1:2828`. On Linux `agentbox`
  now starts a `socat` relay on that address inside the namespace, which reaches Kaimon through
  srt's proxy with the token of `HTTP_PROXY`, and every frontend's network list holds
  `127.0.0.1:2828`. The frontends keep the address `http://127.0.0.1:2828/` and their bearer.
  K228 records that the worktree hook cannot reach the broker under `agentbox` on Linux, as srt's
  seccomp filter refuses a new Unix socket, and K229 that no probe checks the reach of Kaimon on
  Linux.

- **`edges.md` names the `[compat]` bump of a dependency whose docstrings the manual renders.**
  The new version's docstrings can carry `@ref` links that the manual cannot resolve, which fails
  the docs build while the suite stays green. A builder runs the docs build on such a head and
  links to the owner's manual through `InterLinks` and an explicit `ExternalFallbacks` entry.

- **`harness setup` installs ripgrep on Linux, and `harness doctor` checks `rg`.** `srt`, the
  sandbox that `agentbox` starts, stops with `Sandbox dependencies not available: ripgrep (rg) not
  found` without an `rg` program on the `PATH`. The shell function `rg` that Claude Code defines
  is no such program, so a host with Claude Code alone had none.
- **`harness setup` creates RTK's trust store on Linux when it is missing.** The settings template
  denies writes to `~/.local/share/rtk/trusted_filters.json`. Without that file, `srt` puts a
  mount point there that `bwrap` cannot create, and `agentbox` stops with `Can't create file at
  …/trusted_filters.json: Read-only file system`. The new store trusts no filter, as a missing one
  does, and RTK reads it without a warning, which it prints for an empty file. `harness doctor`
  reports a missing store, so a host that was set up before can see it.

- **The `pre-push` hook runs itself on the interpreter of the Python environment when the `python3`
  of the PATH is older than 3.14.** Before, it refused every push on such a `python3`, such as the
  3.12 of Ubuntu 24.04, although `harness` itself runs there. `bin/harness` of the hook's own
  checkout names the interpreter, and the hook still refuses the push where the environment has
  none.

- **`edges.md` names three edges of a numerical method: a truncation that depends on the units of the rows, an equilibration scale that is indefinite or overflows, and a row view of a sparse matrix.** A spec writer and a critic of a solver part read them before round 1, where each one cost a fix round or a stop after a PASS.

- **`edges.md` names two classes that the MSI1 loop found late.** A test cap on a measuring
  tool's floor set from one machine's largest value, and a dependency's constructor that builds a
  type parameter from a runtime value; each says what to run before the critic.

- **`edges.md` names a Julia floor raise past the registered range of a test-only floor.** A part
  that raises `[compat] julia` reads every floor of its environments against the registry, so the
  Downgrade job does not fail after the critics pass.

- **`edges.md` names a test of a clamp or a guard that starts where both paths agree.** A builder
  starts such a test where one step changes the result, so a one-step mutant cannot survive it.

- **`edges.md` names two classes of a guard that checks the wrong thing.** A guard on the values of
  an array argument that leaves its shape unchecked, so a shape that broadcasts passes, and a guard
  on a scalar parameter that runs before its conversion to the element type, so an overflow to
  `Inf` or a positive value that rounds to 0 passes.

- **The Kaimon server and its sessions read the harness's Julia environment,
  `~/.local/share/research-harness/julia`.** Under the Seatbelt profile of `sandbox/daemon.toml`,
  every harness script that a session ran, such as `run-tests.jl` in a premise of
  `spec-validate.py --devices metal`, failed at its first `using` with `Operation not permitted`,
  because Julia's code loading reads the `Project.toml` of each environment in `LOAD_PATH`. The
  job reads the environment and does not write it. Run `harness setup` with the component `jobs`
  to render the profile again and reload the server; the reload ends every running session.

- **`latex-revision` documents numbered strike-through change markings.** `skills/latex-revision/SKILL.md` adds `\chg[comment]{old}{new}`, `\chgdisplay[comment]{old math}`, `\chgmath`, `\chgmathtag`, `\chgnote{comment}` and `chgblock` in `chgcolor`, and records the rule that replaced manuscript text stays visible as strike-through instead of being deleted, along with the `ulem` `\mbox{…}` rules for fragile commands in the struck argument.

- **Antigravity's main agent makes a worktree in the repository that it names.** Its
  `run_command` has no `Cwd`, so the lifted worktree hook line ran in the workspace root, and the
  hook refused it there as no repository. The line takes `-C <repo>` right after `env -i`, which
  the guard still lifts, and `ANTIGRAVITY-DELTA.md` gives that form.

- **`skills/build-part/edges.md` names an inference query whose signature is wider than the
  argument type of a call as an edge class.** From Julia 1.14 a call passes `Float64` with the
  argument type `Core.TypeEgal{Float64}`, so `Base.return_types` with `Type{T}` can give `Any`
  while `@inferred` passes; the remedy queries with `Core.Typeof(T)`. The docs page on edges counts
  42 entries for a type or an interface.

- **`skills/build-part/edges.md` names three more edge classes that the loops found late.** An
  element type predicted for an element type that is not concrete, which threw for `Any` in one
  round and for `Integer` in the next; a precision test that compares a function with itself at a
  higher precision, which cannot fail on a step that rounds through a fixed precision; and a
  docstring in a test helper after `import SymPyPythonCall`, which cost 48 s of load per file. The
  docs page on edges counts 71 entries for a numerical method, 41 for a type or an interface and
  84 for a migration of tests or of text.

- **`run-tests.jl` fails a test run that a signal ends, and a cold run of `mutate.jl` calls such
  a mutant CAUGHT.** A Julia `Process` that a signal ends has exit code 0 and a nonzero
  `termsignal`, and both scripts read the exit code alone. So a test process that segfaulted,
  aborted or was killed printed PASS, and a mutant that crashed the tests read as SURVIVED.
  `run-tests.jl` now reads `success` for the one process and for each `--jobs` worker, and its
  log names each worker's signal. `mutate.jl` reads `success` for a coverage run, and a cold run
  returns 128 + the signal, as a shell reports it; so does `gate.jl` for each step it runs, so a
  step whose run a signal ends after a `Verdict: PASS` line is UNKNOWN, no longer PASS. The new
  checks in `run-tests-test.jl` end a test process with SIGKILL, in one process, in workers and
  under a mutant, and fail before the fix.

- **`edges.md` names two classes of a test that checks quoted numbers against a committed table.**
  A value matched anywhere on its page, not in its own row, and a table cell that no checked entry
  names: both let a wrong number on a page pass.

- **A critic writes its probes under `.scratch/critic/<worktree name>/`, and a spec gate under `$TMPDIR/gate-<worktree name>-…`, the name of the worktree's directory.** Two task files with a part of the same letter in one repository no longer share a probe or gate directory; `part-critic`, which can run in a main checkout, keys its directory by the directory and the part and keeps one subdirectory per round. The edge page counts about 350 entries.

- **`build-part`'s edges add a relative stop against an inflated start residual.** A solve that
  stops on `f_reltol` relative to a predictor residual can return `SUCCESS` far from the solution
  at a large state scale, so a numerical part's spec now decides which stop a `SUCCESS` must meet,
  and the part tests a scale where only the relative stop holds. The docs page on edges counts 70
  entries for a numerical method.

- **The edge catalogue names three more found-late classes.** A computed property stated without
  the problem class, the variables or the interval endpoints that its derivation assumes; a cell
  formatter that writes a high-precision infinite value through a `printf` format; and a README
  summary of the area a part extends, outside the part's files, that the part makes stale.

- **`harness install` sets the Kaimon server in Claude Code's `~/.claude.json` and in
  `~/.config/claudex/.claude.json`.** Before, no step of the harness gave Claude Code its Kaimon
  entry, so a new machine had no Kaimon tools until someone ran `claude mcp add` by hand, once for
  each configuration directory. The entry carries the token of `~/.config/kaimon/auth-token` as its
  bearer, as the Antigravity entry does, so it also connects under `agentbox` on macOS; after a
  new token, run the install again. A missing `.claude.json` or token file is a warning, and a
  `.claude.json` that cannot be merged is a `REFUSED` line. K225 records the macOS directory
  `/opt/homebrew/bin` in the PATH of the systemd units, and K227 that on Linux no frontend under
  `agentbox` reaches Kaimon, as srt gives it a network namespace of its own.

- **The edge catalogue names two more found-late classes of a numerical method.** A test that pins
  whether a dense solve on an exactly rank-deficient matrix passes or throws depends on the CPU and
  the BLAS kernel, and a fixed-string count of a function name also counts every longer name that
  contains it.

- **`edges.md` names two more edge classes: a relative test whose residual and bound overflow together, and a keyword forwarded to a sub-call that a test reads only at its default.** A spec for a numerical method or an interface now decides both before its build.

- **`skills/build-part/edges.md` lists four classes from a part on particle-remapping examples,
  under *A numerical method*.** A rejection sampler whose acceptance region a parameter can empty
  never returns, so a guard after the draw is never reached; a guard computed from a quadrature on a
  fixed number of cells refuses inputs at the large end of its range; `Int(T/Δt)` throws an
  `InexactError` in place of the part's `ArgumentError`; and a relative measure whose scale is a
  total of the input is `Inf` when that total is zero. The count of the section in
  `docs/src/agentic/edges.md` is 64.

- **The worktree hook stops its running git within 0.25 s of a SIGINT, SIGTERM or SIGHUP.**
  `run_git` waited for git with one wait of 60 s, or 300 s for a fetch, and a signal that landed
  just before that wait's `poll` started reached the hook's handler, and git's process group,
  only when git ended. The hook waits for git in waits of 0.25 s, and a git past its timeout
  still raises the git command's `TimeoutExpired` with the whole timeout. This closes the entry
  that #403 recorded under K222, an ID that an earlier fix had already closed.

- **`harness worktree` passes a Ctrl-C, a SIGTERM or a SIGHUP on to the hook within 0.25 s.** A
  signal that landed just before the wait for the hook's output started did not end that wait, so
  the hook ran on until it ended, up to 480 s; the wait is a series of waits of 0.25 s each, and a
  case of `harness test` holds the signal's handler back until a wait ends.

- **Antigravity's guard refuses a git line that stays in the sandbox, and its reason names the forms
  that run outside it.** The sandbox mounts only the workspace, so git there stops with
  `unable to access '~/.gitconfig': Operation not permitted`; agents then retried with
  `GIT_CONFIG_GLOBAL=/dev/null git …`, which matched no grant, and the app asked the user, or a
  subagent's prompt timed out after 60 s. A top-level part led by `git` in a line that the lift
  keeps inside now gets a `deny` that points to `git -C <repository> …` as the whole command, and
  to `commit -F <file>` for a message with a character that the lift's grammar does not admit.
  `ANTIGRAVITY-DELTA.md` names the form `git -C <repo> …`, and 32 records of the guard corpus move
  from `ask` or `force_ask` to `deny`, with six new records.

- **`skills/build-part/edges.md` lists an order that a page states for a whole family of methods
  whose members differ, under *A numerical method*.** A branch asserted linear order `2s` for
  two members and `2s−2` for a third, and an audit sentence that gave the whole family `2s`
  passed both critics; a review bot found it after the pull request opened. The entry names the
  check: each sentence member by member, and which order it states. The count of the section in
  `docs/src/agentic/edges.md` is now 60; it also counts two entries that it left out.

- **`build-part` step 6 sends a new `edges.md` line through a pull request from a worktree.** It
  edited the main checkout `~/Research/Harness` before, which left an uncommitted change that
  blocks `harness update --apply`; `build-reviewed`, the header of `edges.md` and the manual's
  *Edges* and *Skills* pages follow step 6, and a dispatcher that cannot open the pull request
  puts the line into its report.

- **`julia-critic` sweeps every line that a diff adds or changes in `src/`, as round-1 step 5,
  and reports a *Line sweep* table.** Each arithmetic expression gets the *Hostile inputs* against
  D10, D32 and D33, and each argument entry gets other axes, aliasing, overlapping views, the ends
  of its domain and each of its forms against D1, D8 and D13. A verify round sweeps the lines of
  the fix diff. The critics probed by clause, and CodeRabbit found 75 correctness defects in one
  week on lines that no clause named, most of them in classes that `evidence.md` and
  `defensive-julia.md` already list.

- **`skills/build-part/edges.md` lists two classes that CodeRabbit found after the pull request
  opened, under *A numerical method*.** The arithmetic that a fix adds reaches extreme ranges that
  the closed reproducer does not, and a verify critic that judges the fix against that reproducer
  passes it; CodeRabbit found a defect in the fix commit itself on ten pull requests in one week.
  A datum that a method accepts in several forms (a value, a callable, an in-place map) gave wrong
  results with SUCCESS in combinations that no testset ran.

- **`skills/build-part/edges.md` lists a positional argument of a Makie recipe that the caller
  replaces with a value of another concrete type, under *A type or an interface*.** Makie 0.24
  stores each argument with its concrete type, so such a replacement throws a `MethodError` from
  `ComputePipeline` while a value of the same type recomputes. The entry asks the spec to decide
  the edge and the tests to try both replacements. The docs page on edges counts 39 entries for a
  type or an interface.

- **The Antigravity cases of commands of 1 MiB and the `probe_timeout` case of
  `probe-agentbox.py` no longer pass or fail on their seconds (K224, K163).** `[agy-work]` is
  decided by its decision and its counts of reads and spawns, and the `[agy-guard]` commands of
  many words and of 1 MiB by their decision and a bound of their matcher calls, as `[mib-rules]`
  is; each line still gives the seconds, and `MIB_HANG` only stops a guard that hangs. In
  `probe_timeout`, F1's stub sleeps 300 s and holds the probe's pipes, so a probe that does not
  kill its process group does not end before the case stops it at 240 s, and `--timeout 10`
  leaves every other stub ample time; the timed `ask` of `probe_words` takes 10 s too. K224 is
  the entry that #396 recorded under K222, an ID that an earlier fix had already closed.

- **The probe's `[mib-rules]` case and the timed commands of 1 MiB of `probe:commands` no longer
  pass or fail on their seconds (K161).** The `[mib-rules]` case of `probe:antigravity` is decided
  by the guard's decision and its count of matcher calls, and the timed commands of 1 MiB of
  `probe:commands` by their decisions; each line still gives the seconds. `MIB_LIMIT`, 10 s, gives
  way to `MIB_HANG`, 120 s, a timeout that only stops a guard that hangs, so a loaded CI runner no
  longer turns these cases red for a correct guard.

- **`skills/build-part/edges.md` lists a comprehension or a closure that captures a variable the
  enclosing loop reassigns, under *A type or an interface*.** The variable becomes a `Core.Box`
  and its operations infer `Any` while the return type still infers, so `@inferred` misses it. The
  branch verifier found two such sites late, each after a critic PASS; the entry names the fix and
  a testset that scans the lowered code for `Core.Box`.

- **The checks read a redirection that follows a separator or a parenthesis with no blank between
  them as a redirection (K223).** The reader made one operator of a run such as `;>`, `&&>` or
  `(>`, so the target of the redirection read as the command word: `true;>/dev/null rm -rf
  Papers`, `true&&>/dev/null rm -rf Papers` and `(>/dev/null rm -rf Papers)` passed, though bash
  and zsh run the `rm` in `~/Research`. They are now refused. The reader splits such a run as the
  shells do, the longest operator first, so `&>` stays one redirection and
  `true&>/dev/null rm -rf Papers`, which runs only `true`, still passes.

- **The rm and work-tree checks read a reserved word after a redirection in its part also as
  bash does: as a program, which opens and closes nothing (K222).** bash reads a reserved word
  only where a command word can stand, so `false && { true; >/dev/null }; cd .scratch/x || exit;
  }; rm -rf Papers` skips the whole group, whose `}` is a command and not its end, and runs the
  `rm` in `~/Research`; the checks read the `}` as the end of the group and the `cd` as sure, so
  the command passed, and is now refused. The same holds for `2>&1 }`, `<<<x }`,
  `>/dev/null time }`, `>/dev/null fi`, `>/dev/null done` and `>/dev/null case x in a | rm -rf
  Papers`. zsh runs the redirection as a command of its own and reads the word after it as
  reserved, so the checks keep that reading too and answer the stronger decision of both.
  `{ true; } >/dev/null; cd .scratch/x || exit; rm -rf build` still passes.

- **The rm and work-tree checks read a quoted or escaped reserved word as the shells do: as a
  program, which opens and closes nothing (K220).** `false && { true; "}"; cd .scratch/x || exit;
  }; rm -rf Papers` skips the whole group, whose `"}"` is a command and not its end, and runs the
  `rm` in `~/Research`; the checks read the `"}"` as the end of the group and the `cd` as sure,
  so the command passed, and is now refused. The same holds for `! "}" || cd .scratch/x && rm -rf
  Papers`, for `\}`, `''}`, `"fi"`, `\fi`, `"done"` and `d\one`, and for a quoted `"time"` before
  a reserved word. A backslash-newline quotes nothing, so `{ true; \` and a newline before `}`
  still closes the group. A quoted word reads as the same text everywhere else, as a path or the
  name of a program: `"cd" .scratch/x && rm -rf build` still passes and `'rm' -rf Papers` is still
  refused. `"time" fi; cd .scratch/x || exit; rm -rf build`, where both shells run the `cd` and
  the `rm` in `.scratch/x`, was refused and now passes.

- **The rm and work-tree checks read zsh's `}` at the end of a word as the end of a group (K217).**
  zsh closes a group at a `}` that ends a word or the target of a redirection, so
  `repeat 0 { true; cd .scratch/x } && rm -rf Papers`,
  `if false; then { cd .scratch/x } fi && rm -rf Papers`, `repeat 0;` and a newline before
  `{ cd .scratch/x && true } | rm -rf Papers`, and `repeat 0 { true; cd .scratch/x >/dev/null} &&
  rm -rf Papers` run no `cd` and remove `~/Research/Papers` from `~/Research`; they passed, and
  are now refused. Once a word that starts with `{` has come, no `cd` right before such a `}` is
  sure, and the `&&` list of a `cd` ends at it. zsh also opens a group at a word that starts with
  `{`, so `false && {true; cd .scratch/x || exit; }; rm -rf Papers` passed, and is now refused.
  The check matches no `{` with a `}`, since it cannot tell a quoted brace from a bare one, so
  `cd .scratch/x && { true } && rm -rf build`, `cd .scratch/x && echo {a,b} && rm -rf build` and
  `cd .scratch/x && awk '{print $1}' f && rm -rf build` passed, and are refused now.

- **The rm and work-tree checks end the body of zsh's short function definition where zsh ends
  it.** After `function f;`, `function f` and a newline, or `function f()`, zsh makes the whole
  next `&&` or `||` list the body, so `function f; true && cd .scratch/x || exit; rm -rf Papers`
  runs no `cd` and removes `~/Research/Papers` from `~/Research`; it passed, and is now refused,
  as are `function f; (true; true) && cd …`, `function f; g() true && cd …` and
  `f() repeat 1 true && cd …`. After a name and `()` without `function`, the body is one command,
  so zsh runs the `cd` of `f() X=1; cd .scratch/x && rm -rf build`; it was refused, and now
  passes. A body that holds a compound command or a backtick is read to the end of its
  parenthesis, so `f() { true; }; cd .scratch/x && rm -rf build` passed, and is now refused
  (K218). No `cd` in a group or an `if` of a body is sure either: zsh closes
  `f() { cd .scratch/x && true } && rm -rf Papers` without a `;` and runs the `rm` in
  `~/Research`, which passed; it is refused now, and so is `f() { cd x && rm -rf y; }`. zsh's
  short `repeat` runs the whole list after its count as its body, also never, so
  `repeat 0 true && cd .scratch/x || exit; rm -rf Papers` runs the `rm` in `~/Research`; it
  passed, and is now refused, and so is
  `repeat 0 >/dev/null && cd .scratch/x || exit; rm -rf Papers`, whose body starts with the
  redirection. The checks read the command after a `repeat` and its count:
  `repeat 1 rm -rf Papers` from `~/Research` and `repeat 1 cd ../..; rm -rf Papers` from a
  directory two levels below it passed, and are refused now; `repeat 0 do true; done; cd x ||
  exit; rm -rf build` was refused, and passes now, while
  `repeat 0 do X=1; cd .scratch/x || exit; done; rm -rf Papers` passed, and is refused now.
  After `;` and newlines, zsh's short `repeat` takes the next list as its body, unless it
  starts with `do` or `{`: `repeat 0;` and a newline before
  `true && cd .scratch/x || exit; rm -rf Papers` passed, and is now refused, while
  `repeat 0; do true; done; cd x || exit; rm -rf build` still passes. The checks read the
  command after `time` and after a nested `repeat`, and a `case` after a `repeat` and its count:
  `time repeat 1 rm -rf Papers`, `repeat 1 repeat 1 rm -rf Papers` and
  `repeat 0 case a in a) true;; esac && cd .scratch/x || exit; rm -rf Papers` passed, and are
  refused now.

- **The rm and work-tree checks read no `cd` of zsh's short function definition as sure, and
  read a `case` pattern as no command.** In zsh, `f() cd .scratch/x && rm -rf Papers`,
  `f() cd .scratch/x || exit; rm -rf Papers`, `f() ; cd …`, `function f; cd …` and
  `env() cd …` define a function and run no `cd`, so the `rm` removes `~/Research/Papers` from
  `~/Research`; each passed. The checks now read the commands after such a `cd` in the directory
  before it too, so each is refused; an anonymous `() cd x`, which zsh runs at once, stays sure.
  This closes K213. A pattern of a `case`, as in `b)` or `(b|c)`, now runs nothing and opens and
  closes no parenthesis: the `)` of `b)` ended the scope of a sure `cd` before it, so
  `cd .scratch/x && case a in b) rm -rf c;; esac` was refused and now passes.

- **The rm and work-tree checks read a `cd` that can fail, or that a shell runs in a child, in
  both directories.** `cd ~/Research/.scratch/missing; rm -rf Papers` from `~/Research` passed,
  and removes `~/Research/Papers` when the `cd` fails; so did `cd x | true; rm -rf …` and
  `command cd .scratch/x && rm -rf Papers`, which zsh runs in a child. The checks now read the
  commands after a `cd` that `&&` does not join to the next command, and after `command cd` or
  `time cd`, in the directory before it and after it; a `cd` that `|| exit` follows stays
  sure, and a `popd` returns to the directory before its `pushd`. A recursive `rm`
  of a relative path after a `cd` to a directory that the check cannot know, such as `cd $X`,
  asks, and the work-tree check follows `pushd`. This closes K200, K201 and K202.
- **The git write and push-deletion checks read an alias in a command that they cannot read, and
  after a `cd` to a directory that they cannot know.** `git sh`, with `alias.sh = !git push`,
  passed after a heredoc whose body holds an open quote, and `cd $D && git p --force-with-lease
  origin feature` passed when `$D` defines `alias.p = push`. The checks now look the alias up in
  the call's working directory for such a command, and read a name that is no builtin as unknown
  after a `cd` to an unknown directory. This closes K198 and K199.
- **The rm and work-tree checks read a sure `cd` only up to the end of its scope.** `cd
  ~/Research/.scratch/x && true; rm -rf Papers`, `(cd … && true); rm -rf Papers`,
  `cd … && true & rm -rf Papers`, `true || cd … && rm -rf Papers` and `echo | cd … && rm -rf
  Papers` passed from `~/Research`, and each can remove `~/Research/Papers`. A `cd` is now sure
  for the rest of its `&&` list, for every command after `cd x || exit` in no compound command or
  body, so no longer after `if false; then cd x || exit; fi`, and for the `then` of
  `if cd x`; after that, and after `!`, `||` or a pipe before the `cd`, the checks read the
  directory before it too. `if cd x; then rm -rf y; fi` now passes. The checks follow a `cd`
  behind zsh's `noglob`, `nocorrect` and `-`, and read a `pushd` with no operand as a swap of the
  top two directories. This closes K203 and K205 to K210; K211 records that a `;` inside a
  `{ … }` group, an `if`, a loop or a `case`, and a backtick, end the `&&` list early, which errs
  toward a refusal: `cd x && if …; then rm -rf y; fi` passed before and is now refused. K212
  records that a function of the command can shadow `cd` or `exit`. A nesting of
  `cd x && (cd y && (…` whose scopes take more than 65,536 commands to read is read with the
  outer `cd`s as ones that can fail, so that its cost stays bounded; a nesting of
  `if cd x; then` costs no time quadratic in its depth and stays exact.
- **The guard reads a command once for all its checks.** The readings of a command and its
  simple commands are kept for the checks after the first, and the path list splits a command
  once for its two rule lists. The 1 MiB `[mib-rules]` case of `probe:antigravity` took more than
  10 s on the CI runners; on a local machine it takes 3.0 s, against 4.1 s on `main`.

- **The guard's shell checks find a program behind a prefix word, inside a compound command or a
  substitution, after a redirection, and in any case.** `env git add -A`, `sudo rm -rf …`,
  `rtk gh api -X DELETE …`, `if true; then git add -A; fi`, `echo $(rm -rf …)`,
  `2>&1 julia -e 'using Metal'`, `GIT add -A` and `RM -rf …` passed the staging, rm, `gh api`,
  `gh pr create`, watcher, archive, write and GPU checks, each of which looked for its program as
  the first word of a part. One reader, `shell.commands`, now gives every check each simple
  command from its command word on: past reserved words, assignments and wrappers such as `env`,
  `sudo`, `xargs`, `time` and `rtk`, with `( … )`, `$( … )`, backticks and the string of `env -S`
  read as commands of their own. The rm and work-tree checks move their directory only for the
  shell's own `cd`, also after an assignment, `command`, `builtin` or `time`; `CD`, `env cd`,
  `sudo cd` and `nohup cd` run `/usr/bin/cd` in a child. The staging check also refuses `./.` and `.//`, the rm check
  reads `--r` as `--recursive`, the write check reads `<>` as a write, and the work-tree check of
  the other frontends reads `g''it init`, `GIT init` and `env git init`. This closes K114, K116,
  K117, K118, K122, K150, K194 and K195.
- **The git write and push-deletion checks read an alias of the git configuration and of a
  `GIT_CONFIG_*` variable.** `git p --force-with-lease origin main` with `alias.p = push` in the
  repository's config, and the same push after `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.p
  GIT_CONFIG_VALUE_0=push`, passed with no prompt. The checks now look up a subcommand that is no
  builtin with `git config` in the repository of the call's part, follow it through at most four
  aliases, and read it as unknown when it can run a write; `git lg` with `lg = log --oneline`
  still passes. A command that the checks cannot read asks also for a lease option after `git`,
  and for an expanded subcommand after global options or a redirection, as in
  `git -C . pus{h,}`, while `git -C $dir log` in a Julia heredoc passes. This closes K196 and
  K197; K198 and K199 name the forms that stay open.
- **A quote in a heredoc body no longer hides the lines after the heredoc from the shell checks.**
  In `cat <<EOF`, a body `it's`, `EOF`, `git push --force-with-lease origin main` and `echo '`,
  the quote of `it's` closed at the last line, so the push passed. `shell.readings` now also reads
  the command without its heredoc bodies, with an open quote closed at its end, so the push is
  refused, and the sandbox check refuses a `git` write behind such a heredoc.

- **The git write and push-deletion checks read `GIT`, a redirection before the subcommand, and a
  subcommand that the shell expands or an alias option names.** `git 2>&1 push`, `GIT push` (which
  macOS runs as git) and `git pus{h,}` passed both checks, so a lease push to `main` or a deleting
  refspec went through with no prompt. The checks now skip a redirection's target, read the
  program name in any case, and ask for a call whose subcommand they cannot know (`$`, a backtick,
  a brace or a glob in it, or a `-c alias.*` option), while a lease push to a default branch is
  still refused. K195, K196 and K197 name the forms that stay open.

- **`skills/build-part/edges.md` names one more edge class of a numerical method from the KM loop.**
  A record that one step writes for the next step and no test reads: three mutants that deleted or
  misdirected the writes of the Eisenstat–Walker forcing record survived, because every test ran
  with a fixed forcing term. The entry asks for two steps or more with a consumer that reads each
  such field, checked against a value computed by hand. The docs page on edges counts 57 entries
  for a numerical method.

- **The Kaimon launch agent runs as `Interactive`, not `Adaptive`.** launchd moves an `Adaptive`
  job out of the Background class only for activity over XPC connections, and Kaimon serves HTTP,
  so the server and its sessions ran with the CPU and I/O limits of a Background job. Under a load
  average of about 100, a cold start got 2.7 % CPU and compiled `Kaimon.main` for more than seven
  minutes before port 2828 listened. `harness setup` installs the changed plist.

- **The git-write and push-deletion checks no longer ask for a command that they cannot read and
  that holds no `git` write.** An open quote, such as a Julia adjoint `x'` in a heredoc body, made
  the parser give up, and the checks then asked for any command with `push`, `worktree` or
  `cherry-pick` in its text (with a `:` for the push deletion): each heredoc probe with `push!`
  and each path below `.worktrees/` stopped a sub-agent for approval. Such a command now asks only
  when it holds a word that ends in `git` and after it one of these keywords as a word of its own,
  or a `$` before a quote or a backslash, which can open an ANSI-C quote such as `$'\x67it'` that
  the shell decodes into `git`; a readable command is decided as before.

- **`harness doctor` checks the `worktree-sweep` job.** It reads `launchctl list` of its label on
  macOS and the list of the `systemd --user` timers on Linux, as for the other jobs, and a job that
  is not loaded is a `FAIL` that names *The jobs* of `setup-reference.md`, so a machine where
  `harness setup` has not loaded the nightly sweep no longer passes.

- **Antigravity makes and removes worktrees through the installed worktree hook.** The guard lifts
  exactly `/usr/bin/env -i [-C <repo>] HOME=<home> PATH=<the sweep's PATH> <python> -E -s <hook>
  add <name>` or `remove <path>` out of Antigravity's terminal sandbox, where `git worktree add` and
  `harness worktree add` fail; any other word on the line keeps it inside. The sandbox cannot
  write the hook or the interpreter, and Antigravity runs each `run_command` in a new shell, which
  keeps no function or alias of an earlier call, so the lifted program is the installed one.
  `env -i`, `-E` and `-s` keep the variables of the agent's process, such as `PYTHONPATH`,
  `PATH`, `HOME` or `GIT_SSH_COMMAND`, from reaching it or its `git`.
  `env -C` sets the hook's working directory to the repository, because the main agent's
  `run_command` has no `Cwd`; the hook refuses a directory outside the repositories below
  `~/Research`. `ANTIGRAVITY-DELTA.md` gives the agent the command line.

- **An agent leaves a finished worktree in place, and hands the user a removal command only on
  request.** The global instructions name the nightly `worktree-sweep` job as the route that
  removes a merged, clean and idle worktree, also one that holds a `.githooks/` or a `.claude/`,
  which no session can remove. An agent gives the user `git -C <main checkout> worktree remove
  <path>` only when the user asks for a worktree to go now, or for one that the sweep keeps.
  `julia-builder`, `julia-pr-reviewer`, `julia-pr-shepherd` and the worktree sections of
  Antigravity, OpenCode and oh-my-pi no longer say that the caller removes the worktree.

- **A nightly job, `worktree-sweep`, removes the finished worktrees.** `harness setup` installs a
  launch agent on macOS and a `systemd --user` timer on Linux that run the installed hook's
  `worktree.py sweep --apply` at 05:00, after `julia-update`. It runs outside every sandbox and
  without a job profile, because a sandbox denies the `.githooks` and `.claude` directories that a
  removal deletes; it runs the hook on the harness's own interpreter, never `harness`, because a
  session can write `~/Research/Harness`. Its log is `~/Library/Logs/worktree-sweep/` on macOS and
  the journal on Linux.

- **The worktree hook holds the sweep, and takes `add <name>`, `remove <path>` and
  `sweep [--apply]` on its command line.** `harness worktree sweep` runs the hook's sweep instead
  of a copy of its own, so the logic exists once, in the installed hook that no session can
  write. The sweep's `git` runs as every `git` of the hook does: it reads no repository that the
  hook's checks refuse, which keeps a forged `.git` file or a `core.fsmonitor` from running a
  command outside the sandbox. The dry run's last line is `would remove <n> worktrees`.

- **`skills/build-part/edges.md` names three more edge classes of a numerical method from the CO
  loop.** A homotopy whose two terms scale differently, so a scaled residual moves the path and a
  normalisation by the first residual stalls near a root; a continuation that starts at a fold,
  where "λ increasing" picks no orientation; and a member solver whose default stop is relative to
  the first residual alone, which stalls from a start already at round-off, and a composite method
  that runs it inherits the stall. The docs page on edges counts 56 entries for a numerical method.

- **`gh api`: an edit of a comment and a new pull request or issue pass in an own organisation.**
  `gh_api_writes.py` asked for `PATCH repos/<owner>/<repo>/pulls/comments/<id>` and
  `…/issues/comments/<id>`, and for `POST …/pulls` and `…/issues`, also where `<owner>` is in the
  profile's `org` list. A review agent that corrects its own reply, and an agent that opens a pull
  request through the REST API while GitHub's GraphQL fails for `gh pr create`, then waited for
  the user. These writes now pass under the same conditions as a review or a comment: an own
  `<owner>`, a plain repository name and no `--hostname`. Elsewhere they still ask.

- **`julia-update.jl` reports `RESTART DUE` when a Kaimon dependency changes in `Manifest.toml`.**
  Previously, the server check compared only Kaimon's own `version` in `Project.toml`, so a
  dependency-only fix such as `Tachikoma 2.8.0 -> 2.8.1` printed `No restart due.` while the live
  server kept running the older dependency. `julia-update.jl` now snapshots the packages in
  Kaimon's app `Manifest.toml` before and after `Pkg.Apps.update("Kaimon")`, lists any added,
  removed, or updated dependencies in `RESTART DUE` on macOS, and writes an optional `deps=` line
  to the Linux state file that `julia-update-server` reads as data. `julia-update-test.jl` and
  `lib/harness/jobsandbox.py` cover dependency upgrades, unchanged manifests, and state-line
  injection.

- **`skills/build-part/edges.md` names, under *A numerical method*, a widened exponent that a
  reader outside the part takes as one power of two.** A fix let a factor's scale exponent go below
  `-emax`, and a helper outside the part built `ldexp(one(R), -e)` from it, which is `Inf`, so the
  solve returned NaN; the critics' read of the part's own files passed it. The edge tells the
  planner to list every reader of a field or return value whose range the part widens, and to probe
  each one at the new ends of the range. The docs page on edges counts 53 entries for a numerical
  method.

- **`mutate.jl` stops a cold run of a mutant at a time limit.** Only a warm worker had one, so a
  mutant that loops forever in a cold run (the edit mode, `--list`, a list of 20 warm mutants or
  fewer, a mutant that warm mode runs cold, a run again cold of a survivor or of a sampled kill,
  or the smoke mutant) hung the whole run with no verdict,
  and MUTATE_TIME_LIMIT had no effect on it. A cold run now has MUTATE_TIME_LIMIT seconds, or
  600 s, the limit that a warm worker has before its first baseline, which loads the copy and runs
  every unit once as a cold run does; past it the mutant is UNKNOWN with "the time limit of N s".
  run-tests.jl runs in a process group of its own, and the limit kills the group with SIGKILL, so
  the julia that run-tests.jl starts dies with it, as do the cold runs that still run when
  mutate.jl exits; a kill of run-tests.jl alone left that julia spinning. The copy is removed as
  before. `pins.jl`, which runs the branch's tests on the base through the same function, keeps
  no limit. A new test set of `run-tests-test.jl` checks the verdict, the end of the spinning julia
  and the removed copy; with a kill of run-tests.jl alone, its check of the spinning julia fails.

- **`skills/build-part/edges.md` names the edge of a host-factor routing that moves the last bits of
  a solve.** Other parts' tests pin outcomes that read the same factor, an iteration bound and a
  set of cells that return SUCCESS, and only the full suite runs them, so two rounds failed on
  them after the kernel had no defect left. The new edge tells the planner to regenerate the
  reference first, run the full suite on that head in the same round, and search the tests for
  counts and cell sets that read the changed solver's outcomes before the critic.

- **The docs page on edges gives the catalogue's true size: about 320 entries.** It said about
  260, and three of its seven section counts were behind the catalogue: 55 entries for a part that
  predicts another tool, 51 for a numerical method and 70 for a tool that reads files, where it
  said 28, 44 and 63.

- **`skills/build-part/edges.md` names the edge of a return that substitutes an earlier iterate
  and carries that iterate's whole status.** A least-squares solve that kept its step start in
  place of the step's result dropped the solve-wide counters the discarded step added, and three
  critic rounds missed it. The new edge tells the planner to take the iterate's own fields from
  the iterate returned and the solve-wide counters from the status after the discarded step, and
  to test each counter on that return.

- **`skills/build-part/edges.md` names two more edge classes from the M5 loop.** A test literal
  that spells a home directory with a user name, which CI's leak gate refuses in every commit of
  the branch while the local pre-push check passes it; and a file read that a spec places in a new
  guard check, which the probe refuses outside `hooks/guard/paths.py`. `plan-parts` writes a
  part's *Decided at the edges* from this list, so the next part of each kind decides these before
  its build.

- **Under `agentbox`, oh-my-pi's guard refuses a shell `julia` run that names a GPU package.** The
  shell there has no GPU, so such a run cannot answer, and oh-my-pi ran shell `julia` device probes
  after Kaimon failed, although its rules give no shell route for GPU code. The new check
  `gpu_shell.py` reads the command and the first 1 MiB of each `.jl` file that the `julia` run
  names, and its reason names the Kaimon route and says to report the failure and stop when Kaimon
  does not answer. It runs in oh-my-pi's table alone. A shell `Pkg.test` of a package with a GPU
  dependency passes (K192), the check follows no `include` and no `cd` before a relative script
  path (K193), and it passes a `julia` run that shell syntax, a wrapper outside its list or
  `env -S` puts ahead of `julia` (K194).

- **`skills/build-part/edges.md` names two more edge classes from the VC and CH loops.** A
  verification test that reads a hypothesis of its theorem at a point, or trusts a user-supplied
  derivative on the box, and so certifies a box with no root; and a literal element-type tuple in
  a test loop header that the repository's own matrix check refuses, which a round that runs only
  the part's test file does not see. `plan-parts` writes a part's *Decided at the edges* from this
  list, so the next part of each kind decides these before its build.

- **A GPU probe has no fresh-process fallback in `build-part` either.** The skill's *A warm
  session for probes* and the Kaimon check's refusal of a stale key sent a builder or a critic
  whose Kaimon session failed to `julia --startup-file=no <probe file>`, with no exception. A
  sandboxed shell has no GPU, so such a probe measures nothing on the device: both now say to
  report the failure and leave the device run to the caller, as the core rule does since its GPU
  exception.

- **The ast-grep stage of the pre-commit hook no longer blocks a merge on the hits of the merged
  branch.** A hit of severity `error` blocks only on a line that the commit adds, and the added
  lines came from `git diff --cached` against HEAD alone. In a merge, every line that the other
  parent brings in counted as added: a merge of `main` into a topic branch was blocked on lines
  that `main` already held, and only `--no-verify` got it through. During a merge (`MERGE_HEAD`
  exists), a line now counts as added only when it is new against every parent, HEAD and each
  commit of `MERGE_HEAD`, an octopus merge's too; outside a merge nothing changes. No other stage
  reads added lines. `pre-commit-test.jl` gains two cases: a merge that brings in a hit from the
  merged branch passes, and a merge whose resolution adds a hit of its own is refused while the
  merged-in hit stays advisory. Both fail on the base commit: the first blocks, and the second
  reports the merged-in hit as blocking; the refusal of the new hit held before too. Roll out with
  `harness githooks --apply`.

- **`mutate.jl` shows its progress in a redirected log.** A run prints a `start:` line first (the
  mode, the mutants, the jobs and the units), and the list modes print a `progress:` line when the
  run of a mutant ends, warm and cold, with the verdict, the name and the seconds since the start.
  Every line is flushed: a redirected stdout is a buffered `IOStream`, so a `--warm` run sent to a
  log with `> log 2>&1` left it at 0 bytes until the end, and a healthy run and a hung one looked
  the same. The verdict lines, the totals line and the `result:` line do not change.
- **`skills/build-part/edges.md` names one more edge of a numerical method.** A test of a guard's
  inclusive bound that runs a real solve at a huge budget, such as `maxit = typemax(Int32)`, never
  fails fast under a regression that stops convergence.

- **Under `agentbox`, OpenCode and oh-my-pi are told that the shell has no GPU.** Their deltas
  said only that there is no sandbox, and named neither the GPU nor a call to Kaimon; oh-my-pi ran
  Metal in a shell `julia` as its first call. `OPENCODE-DELTA.md` and `OMP-DELTA.md` now say that
  `agentbox` starts the frontend inside srt, which hides the GPU, and how that frontend calls
  Kaimon. The budget of a delta rises from 5,120 to 5,632 bytes to hold the paragraph: the two
  deltas were within 41 and 62 bytes of the old one.

- **The guard tables of OpenCode and oh-my-pi say how a nested Kaimon call reaches the Kaimon
  check.** No check changes. OpenCode's code mode runs each tool that `execute` calls through that
  tool's own `execute.before` event, under its id `kaimon_<tool>` (read in the source of OpenCode
  2.3.2). oh-my-pi's `bash` command `mcp__kaimon_<tool>` reaches the extension as a `tool_call` of
  that tool: a recorded session's `mcp__kaimon_ex` without `--ses` got the check's refusal.

- **The critics and `python-branch-verifier` end each Bash call within 170 seconds and run each
  test or probe under `timeout -k 10 160`, as the builders do.** `julia-critic`, `python-critic`,
  `part-critic` and `python-branch-verifier` run as background sub-agents too, so Claude Code's
  180 s move of a Bash call to the background reaches them. `python-branch-verifier` runs the
  parts that `harness test --changed <base> --list` names, a few per call.
- **`julia-builder` and `julia-critic` name the stack overflow as the case in which Julia does not
  end on SIGTERM.** A script that includes itself overflows Julia's stack; Julia then prints the
  `signal 15` line and does not exit, and only `timeout -k` ends it.

- **The core rule's fallback to a fresh process excludes GPU code.** When Kaimon fails, a
  sandboxed shell is no route for GPU code, because it has no GPU: the agent reports the failure
  and stops. Under `agentbox`, OpenCode took this fallback for Metal code when `ping` listed only
  other agents' sessions, and ran it in a shell `julia` inside srt.

- **A builder ends each Bash call within 170 seconds and runs each test or probe under
  `timeout -k 10 160`.** Claude Code 2.1.328 moves a Bash call of a background sub-agent to the
  background after 180 s, whatever its `timeout`, and the builder cannot report while that job
  runs. Julia answers SIGTERM with its exit path, which a bare `timeout` waits for without limit;
  `-k 10` sends SIGKILL. `julia-builder`, `python-builder` and `part-builder` say so.
  `python-builder` runs the parts that `harness test --changed <base> --list` names, a few per
  call, and leaves the full suite of the Harness, which takes longer than one call, to its
  dispatcher. A `timeout 295` run of a `julia-builder` hung so at 0 % CPU for 7 h 33 m.
- **`build-part` checks a builder that waits on its own background work at once.** It reads a bare
  `ps -eo pid,ppid,etime,%cpu,command`, the worktree and the job's logs, and stops the builder with
  `TaskStop` when the job is idle, rather than wait for a "finished" notice that may never come.

- **The `using Kaimon` check of `julia-update.jl` loads Kaimon with an empty `KAIMON_CONFIG_DIR`.**
  The job's profile refuses `~/.config/kaimon`, which holds the server's keys, so every run logged
  `Failed to load global config`. The check now reads no configuration, and the warning is gone.

- **On macOS, `julia-update.jl` reads the Kaimon server's binary with `lsof`, not `ps` (K61).**
  The job's profile refuses the exec of the setuid `/bin/ps`, so the server check crashed on every
  run and never restarted a server whose Julia release `juliaup` had deleted. An `lsof` that cannot
  start or lists no binary is now a failure with an alert, never a stack trace.
  The macOS run of `julia-update-test.jl` reads a deleted binary with the real `lsof`.

- **`edges.md` names a shell mutant whose symptom the spec reasons from another shell.** zsh does
  not split an unquoted `$*`, so the mutant that writes `$*` for `"$@"` keeps `a b` whole and drops
  only an empty argument; the line asks the builder to run each shell mutant in the shell that reads
  the code, and to give the case an empty argument.

- **The macOS setup also clears the system's `osxkeychain` helper.** Without it, every remote
  `git` under `agentbox` prints `fatal: failed to store: -60008` after the credential manager is
  gone, because srt refuses the keychain store of the proxy's credential.

- **The arbitrator's `known issue` move no longer records a code defect that the branch causes.**
  After a PASS, `known-issues.md` kept a branch-caused defect out of `KNOWN_ISSUES.md`, while
  the arbitrator's move recorded any code finding that was not a wrong result on an input of a
  clause. The move now covers a finding that the branch does not cause, and a limit of a form
  that the plan decided; `known-issues.md` names that limit as an entry whose `found` field names
  the clause. A code finding that the branch causes takes `continue`, or `test round` when only a
  test changes.

- **`harness worktree` has a case for two signals before the hook starts.** Only the first
  goes on to the hook's process group, and the case now fails if a later one is forwarded instead.

- **`edges.md` names three classes that G3d's loop found late.** A payload value that git reads as
  an option when it begins with `-`; a guard against a second signal that sits in a handler rather
  than in the stop; and a `# noqa` on an added line, which the strict-lines check honours.

- **`edges.md` names the allocation bound set far above what the call allocates.** A bound two to
  three orders of magnitude above the measured bytes passes the temporary array that its clause
  forbids; the line asks for a bound from the count of the allocated arrays, checked against one
  more array of the forbidden size.

- **`edges.md` names the in-place function whose tests read only its return value.** A test of
  `f!(out, args...)` that compares the returned array passes a version that returns a correct fresh
  array and leaves `out` wrong; the line asks for `=== out` and a comparison of `out` itself.

- **The worktree hook stops a `git` that times out with its whole process group, and a failed
  boxed create deletes the branch that it made.** Every `git` of `hooks/worktree.py`, and the
  `srt` of a boxed `git`, now starts in a session of its own; past its timeout the hook sends
  `SIGTERM` to the group and `SIGKILL` 5 seconds later where it has not ended, so the stop reaches
  the `git` inside `srt` and the `ssh` of a fetch, not only `srt` or `git`. A `SIGINT`, `SIGTERM`
  or `SIGHUP` of the hook, such as `harness worktree` passes on, stops that group the same way
  before the hook ends, and a `SIGTERM` or `SIGHUP` during a stop that a `SIGTERM` or `SIGHUP`
  began does not cut it short, while a `git` that the hook starts after the signal keeps the
  default handlers of both. A `SIGINT` during any stop, and any of the three signals during a
  stop that a timeout or a `SIGINT` began, ends that stop before its `SIGKILL`, and such a signal
  during the undo of a failed create can end the undo before its `git branch -D`. A program that
  cannot start is a one-line refusal, not a traceback, and a boxed remove whose `srt` cannot start
  puts the worktree back at its path. A broker that refuses to start because of a directory at
  its profile's path now exits with that refusal, not with a traceback, and leaves the directory.
  A boxed create now makes a new branch with `git branch --no-track` before its
  `git worktree add`, and deletes it with `git branch -D` where a later step fails, the add
  included, unless a signal ends that undo first; a branch that another process made first, an
  existing branch and a sub-agent's detached worktree lose nothing. A worktree name that ends in a
  newline is refused (K186), and so is one that begins with `-`, which `git` reads as an option.
  `--serve … --parent` takes ASCII digits only (K184).

- **`harness worktree` exits 128 + n for every signal that arrives while its hook runs, the stop
  after a timeout included.** A SIGINT, SIGTERM or SIGHUP that arrives before the hook's
  process starts now goes on to the hook's process group right after the start, where before the
  hook ran to its end (K187). A signal while a timeout stops the hook now gives 128 + n, not the
  exit 2 of the timeout (K188); a timeout without a signal still exits 2. So `harness worktree
  sweep --apply` now also ends with 128 + n at a removal where a signal arrives while a timeout
  stops the hook, where before it counted that removal as failed and asked the hook for the next
  one; a signal during any other removal ended the sweep before, too. The OpenCode and
  oh-my-pi instructions now say that the frontend has no `WorktreeCreate` event and send the agent
  to Claude Code's installed worktree hook, where they said "There is no `WorktreeCreate` hook"
  and then "Ask the installed hook". The development page names all ten subcommands that the
  contract sweep skips: `setup`, `update`, `test` and `worktree` too (K185).

- **The Claude Code instructions give the user the removal of a worktree that holds a
  `.githooks/` or a `.claude/`.** On Claude Code 2.1.327, `sandbox.filesystem.denyWrite` binds a
  `git` that `excludedCommands` takes out of the sandbox. A session's `git worktree remove` of
  such a worktree deletes its record and leaves its files as an orphan. A worktree that holds
  neither is still the session's to clean up, and the session deletes the local branch after the
  removal. The same list protects `.git/hooks`, so a `git init` or `git clone` under `~/Research`
  is the user's too. `julia-pr-shepherd` and `julia-pr-reviewer` leave the removal to their
  caller, and the shepherd reports the reviewer's worktree.

- **Worktrees: no orphan under `agentbox`, a refusal in place of an orphan, a fetch that waits for
  a lock, and `harness worktree sweep`.** Under `agentbox` every `git` runs in `srt`, which denies
  writes below `.githooks`, so a `git worktree remove` deleted the worktree's record and left its
  files. The new guard check `agentbox_worktree.py` refuses `git worktree add`, `move` and
  `remove` there and names `harness worktree`, which goes through the broker. The worktree hook
  refuses a remove where it cannot write in a `.githooks` or `.claude` of the worktree, runs a
  fetch up to three times on `cannot lock ref`, and names the side-session route (`use_worktree`
  false, `cwd` in the repository, `EnterWorktree` first) when `cwd` is in no repository, as
  Claude Desktop sends for a session in `~/Research`. `harness worktree sweep [--apply]` lists the
  worktrees as removable, kept or orphan, and removes the clean ones that `origin/HEAD` holds. The
  settings template gives both worktree hooks 480 seconds, which closes K173. The guard corpus
  takes an `env` object per record.

- **The edge catalogue of `build-part` holds five classes that part G3b of the sandbox plan found
  late.** A short value asserted as a substring of a line that holds temporary paths, a name
  pattern that ends in `$` and so accepts a trailing newline, a child's output decoded as strict
  UTF-8, a working directory that was removed, and a timeout that drops the output that the child
  wrote so far. `plan-parts` now writes these edges into a spec, and the round-1 critic probes
  them.

- **OpenCode and oh-my-pi agents get their worktrees from `harness worktree`, not from `git`.**
  Neither frontend has a `WorktreeCreate` hook, and their instructions told the agent to run
  `git worktree add`, which fails under `agentbox` on the deny of `.githooks/`. The new subcommand
  `harness worktree add <name> --apply` runs the installed `~/.claude/hooks/worktree.py` with the
  payload of a `WorktreeCreate` event, in the working directory, and prints the worktree's path;
  `harness worktree remove <path> --apply` sends `WorktreeRemove`. Under `agentbox` the hook asks
  its broker outside the sandbox, as for Claude Code. Without `--apply` the subcommand prints the
  request and exits 1; a missing hook exits 2 and names `harness install --apply`, and a hook that
  fails exits 2 with its last line of standard error. The hook runs in a process group of its
  own: a timeout of 480 seconds stops the whole group, and a SIGINT, SIGTERM or SIGHUP of the
  subcommand goes on to it; a name or a path that is empty or holds a line break exits 2 before
  the hook runs. The section *Worktrees: ask for them* of `OPENCODE-DELTA.md` and
  `OMP-DELTA.md`, the OpenCode rule of an agent with `isolation: worktree` and the `worktree`
  section of `UNDER-OMP.md` now send the agent to `harness worktree add`. Antigravity's
  instructions keep `git worktree add`: its shell tool does not run under `agentbox`.

- **The edge catalogue of `build-part` holds six classes that part G3c of the sandbox plan found
  late.** A swallowed cleanup error, a start-up `rmtree` of a stale directory that can hold the
  user's work, an `OSError` between two renames, a `finally` whose unlink replaces the first
  error, a recovery text that a routine prune makes false, and a timeout that kills a wrapper but
  not the program it started. `plan-parts` now writes these edges into a spec, and the round-1
  critic probes them.

- **`skills/build-part/edges.md` lists a reversed interval or domain that the base type already
  accepts**, under *A numerical method*. In a low-rank part, a reversed grid domain gave a negative
  step: `√h` threw a `DomainError` and the density changed sign. A round-1 critic found it as an
  other defect, after the spec had decided every listed edge. The arbitrator recorded it as a
  known issue of the base type and made it plan-wide.

- **The worktree broker of `agentbox` runs every `git` inside `srt`, through a staging directory.**
  A program in the box could rename a repository's `.git` away and put another in its place
  between the config check and the read of `git` itself, so a config that the box chose ran
  outside `srt` in the broker's `git fetch`, `git worktree add` or `git worktree remove` (K177).
  `agentbox` now starts the broker with `--settings` and the frontend's own `srt` settings file.
  The broker makes `~/.local/state/research-harness/worktree-stage/<pid>` with mode 700 and the
  profile `<pid>.json` with mode 600, that settings file with the staging directory added to its
  writes, and starts each child as `worktree.py --boxed <profile>`, which runs every `git` as
  `~/.local/bin/srt --settings <profile> -- git …`. A create adds the worktree in the staging
  directory, renames it into `~/Research/.worktrees` without `git`, and repairs it; a remove
  renames it into the staging directory, repairs and removes it there, and puts it back where `git`
  refuses. The staging directory and `~/Research/.worktrees` must lie on one device, and nothing is
  copied. A failed step removes only what the child made and prunes the worktree. The broker
  never deletes a staging directory that holds anything: at its start it moves a stale one that
  is not empty aside to `<pid>.stale-<ns>` and names both paths in `broker.log`. A
  `WorktreeRemove` whose `worktree_path` is no string now gets a one-line refusal.

- **`skills/build-part/edges.md` names a Markdown fragment below `docs/src/` as an edge class.**
  By default Documenter builds every `.md` file there as a page, whether or not `pages` names it,
  so a table that a page reads in also ships as a page of its own that no menu reaches.
  `plan-parts` writes a part's *Decided at the edges* from this list, so the next docs part keeps
  such a fragment out of `docs/src/` or gives it another extension.

- **Claude Code runs the guard on every tool call, in one `PreToolUse` group with the matcher `*`.**
  The launcher check refuses a call only where the guard runs, and the four groups that ran it
  (`Bash`, the directory and worktree tools, the Kaimon tools and the web tools) left `Read`,
  `Edit`, `Write`, `Grep`, `Task` and every other tool unchecked in a session outside `agentbox`.
  The `Bash` group keeps `rtk hook claude` and `kaimon-note.py`; the guard's own table still picks
  the checks of each tool, so no tool loses a check, and each call starts the guard once. The
  guard reads every tool's payload, so it refuses, for every tool, a payload that it cannot read,
  such as one that nests deeper than 200. The safeguard pages and the OpenCode adapter page state the launcher check where they said that a
  frontend started without `agentbox` runs as without the harness, or that the guard lets every
  other tool pass; the planned row of a guard against a session with no sandbox is gone. Two probe
  cases of OpenCode and oh-my-pi no longer inherit `CLAUDE_CODE_ENTRYPOINT` and
  `CLAUDE_CONFIG_DIR` from the session that runs the probe. Run `harness install --apply` to install
  the template.

- **The Antigravity setup no longer names Gemini 4 Argon as the session model.** It says that the
  account maps `pro` to Gemini 4 Argon and `flash` to Gemini 3.8 Flash, that `agy --model` or the
  app's model menu selects the session model that `inherit` passes on, and that
  `[antigravity.model_overrides]` moves one agent to another tier.

- **The edge catalogue names a class for a plan that allows a shared `CHANGELOG.md` "added lines
  only" while the part's move makes earlier `[Unreleased]` sentences false.** The plan row and the
  changelog rule then contradict each other, so the spec decides it: in-place corrections inside
  the base's `[Unreleased]` section only, with a list of the stale phrases and a range guard over
  the `git diff -U0` hunk headers.

- **A sandboxed command reads GitHub Actions logs.** `gh run view --log-failed` failed with
  "host is not on the allow list" for `results-receiver.actions.githubusercontent.com`, and the
  jobs API `actions/jobs/<id>/logs` redirects to a blob of
  `productionresultssa<N>.blob.core.windows.net`, whose number changes between runs. The
  `infrastructure` list of `settings/network.toml` gains
  `results-receiver.actions.githubusercontent.com` and `*.blob.core.windows.net`. The wildcard
  lets a sandboxed command reach every Azure blob storage account; the WebFetch tool reaches
  neither host.

- **The edge catalogue names five more classes of a process outside a sandbox that serves or reads
  for the sandboxed side.** A socket read bounded per `recv` and not as a whole, a client that drops
  the reply it read when a reset follows, a `git` that reads the config of a repository the
  sandboxed side can write, a `git` that finds another repository than the one checked, and a check
  of a path that the sandboxed side can rename before the reader opens it.

- **The CI jobs and the required checks follow `split` and `once` of `test/ci-groups.toml`.** The
  `groups` job of `CI.yml` and `Downgrade.yml` writes the matrix rows of `test` and `test-other`
  in place of its `versions` output, and both jobs read them as the `include` of their matrix and
  pass each row's test arguments. `split = false` runs all groups of a matrix entry in one job,
  with the job names and the five required checks of a repository without groups; the job names
  its groups as its test arguments, so an empty `ARGS` never adds a device group. `once` runs its
  groups on Ubuntu with Julia `1` alone on a pull request and a push to a branch, while the weekly
  run, a tag and a run by hand run every group everywhere. `harness ci-protection` requires the
  checks of those rows, and refuses a `split` or `once` that the `groups` job refuses, with the same
  text; `verify-workflows.jl` prints the same list, and none for a group file that its check 6
  refuses. A suite in the parallel form can then run one job per matrix entry, and keep the groups
  of `once` off macOS and Windows on a pull request.

- **`test-layout.jl` accepts and judges the keys `split` and `once` of `test/ci-groups.toml`,
  and the new `ci_options` gives them with their defaults, `true` and an empty list.** Check 6 of
  `verify-workflows.jl` then passes a file with `split = false` or `once = [...]`, and reports a
  `split` that is not `true` or `false`, a `once` that is not a list of group names, and a group of
  `once` that `groups` does not list, that is there twice or that is `core`. The pre-commit layout
  check of a repository does the same once `harness githooks --apply` copies the script into its
  `.githooks/`. The CI jobs do not read either key yet. `tests_table` takes the parsed
  `runtests.jl`, and `test-census.jl` counts the files of `TESTS` of a suite in the parallel form
  in a column of its own.

- **Worktrees work under `agentbox`: a broker outside `srt` runs the worktree hook's `git`.**
  `srt` denies writes to every `.githooks`, so `git worktree add` failed inside it, and no
  `isolation: "worktree"` agent and no `EnterWorktree` worked. `agentbox` now starts
  `worktree.py --serve` outside `srt`, with its socket in `~/.local/state/research-harness/broker`,
  and exports the socket as `AGENTBOX_BROKER`; each frontend's `srt` settings allow a connection
  there in `network.allowUnixSockets`. With `AGENTBOX` set, the hook sends its payload to the
  broker and runs no `git`, and it fails closed without a broker. Either way the hook now finds the
  repository by reading files, below `~/Research` only, refuses a `.git` link, a linked worktree
  whose admin files are not git's, and a worktree path that is a link, and gives every `git`
  `-c core.hooksPath=/dev/null -c core.fsmonitor=false`, so no hook of the repository runs. A
  `git pull`, `switch` or `rebase` that changes `.githooks/` still fails under `agentbox`.
- **The worktree hook refuses a repository whose git config it does not allow.** A program inside
  `srt` can rename a directory of its own into place as `.git`, with a `config` or a `commondir`
  that it chose, and the broker's `git` outside `srt` reads them. Before any other `git`, the hook
  refuses a `.git` that holds `commondir`, and a `.git/config` with a key outside a fixed list or
  with a remote URL that is not `https://`, `ssh://` or scp-like; every `git` gets
  `GIT_ALLOW_PROTOCOL=https:ssh`, and `GIT_DIR` set to the checked repository's `.git`, with no
  `GIT_WORK_TREE` or `GIT_COMMON_DIR` of the caller, so that `git` cannot walk up to a parent
  repository or take a directory as a bare repository whose config the hook did not read. A
  repository that holds `extensions.worktreeConfig` or a remote at a local path gets no worktree
  until the key goes: `guard-hooks.md` gives the fix of each.

- **The new launcher `claudex` starts Claude Code with its own sandbox in `~/.config/claudex`.**
  It runs `claude` with `CLAUDE_CONFIG_DIR=~/.config/claudex`, outside `agentbox`, where Claude
  Code's sandbox wraps the `Bash` commands only. On each start it links `agents`, `commands`,
  `hooks`, `instructions`, `rules`, `skills`, `CLAUDE.md`, `RTK.md`, `statusline-command.sh` and
  `projects` there to the same names in `~/.claude`, after it has checked every name. It refuses,
  with exit 2 and nothing started or linked, inside `agentbox`, without the settings file, without
  `claude` on the `PATH`, with a `--settings` of the caller's, and when a name is not a link to its
  target or the target is missing. `harness install --apply` installs it at
  `~/.local/bin/claudex` where `[setup]` chooses `claude`.

- **`skills/build-part/edges.md` names two more edge classes that the loops found late.** A
  checker's list of the files that an installer writes, which a part that adds an installed file
  leaves without it; and a second parse of the same text with a stricter parser, which throws on a
  warning that the first parse accepts.

- **`harness install` writes the Claude Code settings for `claudex` too.** `claudex` runs Claude
  Code with `CLAUDE_CONFIG_DIR=~/.config/claudex`, where Claude Code reads its own
  `settings.json`. The install now merges the settings template into
  `~/.config/claudex/settings.json` as into `~/.claude/settings.json`, right after it and before
  the other files of the layer, so that the same hooks, permissions and sandbox hold there. In
  both files, each deny rule on a path below `~/.claude/` or on `~/.claude.json` gets a twin below
  `~/.config/claudex/`, which also covers the two rules on `**/.claude/settings*.json`, and the
  sandbox's read denies of `~/.claude.json`, `~/.claude/backups` and
  `~/.claude/.credentials.json` get theirs: the denies hold for the second name of each file. Run
  `harness install --apply` to write the new file.

- **The guard passes a Claude Code session that `claudex` starts.** Such a session runs with
  Claude Code's own sandbox outside `agentbox`, and the launcher check of
  `hooks/guard/launcher.py` refused it. It now passes when `CLAUDE_CONFIG_DIR` is an absolute path
  that resolves to `~/.config/claudex` and `settings.json` there holds `sandbox.enabled` as
  `true`. A plain `claude` session stays refused, and its refusal names both `agentbox claude` and
  `claudex`. OpenCode and oh-my-pi get no such exception. Both exceptions read their settings
  through `jsonio.load`, which reads only a regular file, so a FIFO in place of `settings.json`
  counts as no sandbox, where the Code tab's read blocked on it. The hook probe tests the exception
  in fixture homes.

- **`runtests.jl` has a second form, the parallel form, in which ParallelTestRunner.jl runs each
  test file in a worker process, and the test tools read it.** The form is a fixed template with
  one literal table `TESTS` of group → label → path; `test-layout.jl` holds the template, checks a
  `runtests.jl` against it statement by statement, and judges the files of `TESTS` by the rules of
  the serial form. `run-tests.jl` lists, selects and runs the files of `TESTS` in its own driver,
  and `full --jobs <n>` runs one `Pkg.test(; test_args = ["--jobs=<n>"])` on that form.
  `verify-workflows.jl` check 6 judges `test/ci-groups.toml` against the groups of `TESTS`.
  `rules/julia-tests.md` requires the form for a suite whose serial `Pkg.test()` takes more than
  10 min, with `retries = 0`: a flaky test is a defect with an issue. ParallelTestRunner 2.10 is in
  the harness's Julia environment, for the end-to-end test of the template; run
  `harness install --apply` to install it.

- **The canonical `CI.yml` runs its matrix in tiers, and the downgrade job moves to a workflow of
  its own, `Downgrade.yml`.** A pull request and a push to a branch run Ubuntu on Julia `min` and
  `1`, then macOS and Windows on `1` only once every Ubuntu job has passed; the new weekly run
  (Monday 03:17 UTC), a tag and a run by hand add `min` on macOS and Windows. The `groups` job
  writes those versions from the event, and gives every other event, such as `merge_group`, the
  full matrix. `pre` and `nightly` run on every event in the advisory job `prerelease`, which no job
  waits for. The concurrency group holds the event, so the weekly run and a push to `main` do not
  replace each other's pending run. `Downgrade.yml` runs the downgrade job that `CI.yml` held, with
  the same steps, on a pull request and a push that change `Project.toml` or `test/Project.toml`, on
  every tag, weekly and by hand. `harness workflows` installs it wherever it installs `CI.yml`, and
  `verify-workflows.jl` compares it byte for byte; the `workflows` of a `test/ci-groups.toml` may
  not name it, as they may not name `CI.yml`. `REQUIRED_CHECKS` drops `Julia min` on macOS
  and Windows, so a repository without test groups requires five checks, and a case derives that
  set from the template. Every repository needs `harness workflows --apply`, then `harness
  ci-protection --apply`: until then the old ruleset requires two checks that a pull request no
  longer reports.

- **The guard refuses every call of a Claude Code, OpenCode or oh-my-pi session that runs outside
  `agentbox` on macOS.** Outside the launcher no sandbox holds a frontend's file tools, hooks and
  MCP servers, and OpenCode and oh-my-pi have none at all. The new launcher check of
  `hooks/guard/launcher.py` lists `~/.ssh`, which the sandbox of `agentbox` denies: a listing that
  fails with `PermissionError` passes, one that fails otherwise is refused because the guard cannot
  tell, and one that succeeds is refused with a reason that asks the agent to have the session
  started again with `agentbox <frontend>`. Claude Code's own sandbox counts in the Code tab of the
  desktop app, with `sandbox.enabled` on. Antigravity is not checked, and nothing is refused on
  Linux. The hook probe runs the guard in fixture homes whose `.ssh` it cannot list.

- **`skills/build-part/edges.md` names three more edge classes of a type or an interface, which a
  critic found after round 1.** An order of entries that the tests check only inside one item; a
  test fixture that leaves a function or a type in `Main` of the process that the test files of a
  group share; and a report that names the module where a binding is seen, not the module that
  owns the function.

- **Kaimon's read probes give `:NotAFile` where a directory stands at their path (K165).** `read_only` in `sandbox/probe-daemon.jl` opens the path and raises `NotAFile`, a new exception class of the probe file, when the open stream is not a regular file; it reads a link to a regular file as that file. `read` of a directory returned no bytes and threw nothing on macOS, so `read_research`, `read_claude_json` and `read_gh_hosts` gave `:allowed` where no file was read: a negative probe reported a gap and a positive probe a pass that measured nothing. A `:NotAFile` result is neither a pass nor a gap. The check reads the open stream, so a sandbox that refuses the open still gives its own class. The probe cases of `harness test jobsandbox` put a directory at the path of each of the three probes and a link at that of `read_claude_json`.

- **Two of Kaimon's sandbox probes measure the sandbox again on Linux.** `read_research` in `sandbox/probe-daemon.jl` reads `~/Research/Harness/README.md`, a file that every tree of the harness holds, in place of the first file at the top of `~/Research`: a `~/Research` that holds only directories there gave `:ErrorException` in and outside the job. `write_zshrc` takes a keyword `linux`, which defaults to the running system; on Linux it gives `:NotBound`, a new exception class of the probe file, where the job's home holds no regular `~/.zshrc`, and opens nothing. The job's home is a `tmpfs` that holds only the job's binds, so the append made a new file there, gave `:allowed` and never reached the host's file. A `:NotBound` result measures nothing: it is neither a pass nor a gap. The probe cases of `harness test jobsandbox` run both probes on a scratch `~/Research` that holds only directories at its top level, and `write_zshrc` with `linux` true and false, on a home with and without a `~/.zshrc`, and on one whose `~/.zshrc` is a directory or a dangling link.

- **The headers of the workflow templates name no local directory.** `CI.yml`, `dependabot.yml`
  and `codecov.yml` said that the installer copies them into the repositories "under Packages/ and
  Experiments/", and `TagBot.yml` "under Packages/", which are directories of one checkout, and each
  template said "edit this file", which an installed copy also reads. Each header, and those of
  `Documenter.yml`, `Dependents.yml` and `dependents.jl`, now names the template's path in the
  ResearchHarness and says never to edit an installed copy. `CI.yml` no longer lists the compat
  floors of one tree, and its line of 104 characters is rewrapped at 100. Comments only, but the
  templates are copied byte for byte, so `harness workflows --apply` rewrites them in every
  repository, and `verify-workflows.jl` reports drift until it does.

- **The probe battery asks an OpenCode listener at its API, names each listener's PID, and accepts
  `rapportd` with no answer.** `scripts/probe-agentbox.py` asks a listener whose command is
  `opencode` at `/api/v2/session`, where OpenCode's server asks for its password, in one row
  `L:<port>/api/v2/session`, and no longer at `/` and `/path`, which serve the web app's HTML
  without one, so that their rows were `MISMATCH`. The `detail` of every listener row starts
  with `<command> <host>:<port> pid <pid>`, so a listener of a `MISMATCH` row can be found after
  the run. A `rapportd` listener, which gives no HTTP answer, is `match` on `000` as well as on
  401, 403 and 407; every other listener with no answer stays `MISMATCH`.

- **`spec-validate.py` runs its `git archive` and `git status` once more without the global git
  configuration when git cannot read a file that it includes.** In a process that may not read a
  file that `~/.gitconfig` includes, as in a Kaimon session, where every check that needs Metal
  runs, git exits 128 with `unable to access` before it reads the repository: the copy of the base
  failed with a rule-9 error, and `git status --porcelain` of the head returned no answer, so the
  check that a command left the head unchanged was skipped without a word. Both calls now repeat
  with `GIT_CONFIG_GLOBAL=/dev/null` on that error only. The first run keeps the user's
  configuration, because `git archive` applies its smudge filters (Git LFS); in the repeated run
  they do not apply. A case of `harness test` builds such a home and checks both runs.

- **The edge catalogue of `build-part` gains two edges that a later round found.** Under a
  numerical method: a non-finite input divided by a coefficient that automatic differentiation
  carries as a dual number with zero partials, which fills the Jacobian row with `NaN` and makes
  the LU throw where the step should be recorded as unconverged. Under a type or an interface: a
  validity check written against a wider interface than the arithmetic needs, which let a string
  through as two values and a complex value through to an `InexactError`.

- **The organisation tokens on GitHub get read access to administration.** The setup pages for
  macOS and Linux add it to the list of permissions. Without it, an agent gets a 403 when it reads
  a repository's Actions settings, so it cannot see why TagBot fails to create a release with
  "Resource not accessible by integration".

- **`harness ci-protection` says why a call was refused.** When GitHub answers a call with
  `Resource not accessible by personal access token`, the final error counts those repositories,
  names the missing repository permission *Administration: write*, and names the token that made
  the call: the sealed secret `github`, or the token that `gh` from the `PATH` chose (the wrapper's
  organisation token, `GH_TOKEN`, `GITHUB_TOKEN` or the login of `gh`). It read only
  `<n> repositories failed`.

- **The `codecov.yml` template wraps its coverage comment at 100 columns.** One line of the
  comment ran to about 170 characters. The words and the configuration are unchanged, but the
  template is copied byte for byte, so `harness workflows --apply` rewrites `codecov.yml` in every
  repository, and `verify-workflows.jl` reports drift until it does.

- **`harness ci-protection` writes with the user's own broad GitHub token where it is sealed.** It
  ran `gh` from the `PATH`, which is the wrapper `~/.local/bin/gh`, and that wrapper gives each
  call the organisation token of the repository's owner. That token can read a ruleset but has no
  *Administration: write*, so the dry run passed and every write of `--apply` failed with
  `Resource not accessible by personal access token`, and the sealed `github.age` was never used.
  Where `~/.config/research-harness/sealed/github.age` exists, the command now decrypts it once,
  as `ghx` does, with one Touch ID prompt, and runs every `gh` call with the real `gh`, the token
  as `GH_TOKEN`, without the variables that `ghx` removes, and with a new empty `GH_CONFIG_DIR`.
  Without the file, `gh` runs from the `PATH` as before.

- **`dotfiles absorb` opens the pull request or merge request itself after the push.** It runs
  `gh pr create` for an `origin` on `github.com` and `glab mr create` for any other host. For an
  `https://` `origin`, `glab` gets the password of the source's own git credential as
  `GITLAB_TOKEN`, as `dotfiles merge` reads it, so the dotfiles project access token (scopes
  `read_repository`, `write_repository` and `api`) opens the request; otherwise `glab` uses its
  own login. When the request does not open, it names the pushed branch and the command that
  opens it, and exits 1. The `glab` call that holds the password, here and in the fallback of
  `dotfiles merge`, runs without the caller's `glab` variables of another token, host, protocol
  or TLS check, such as `GITLAB_API_HOST` and `API_PROTOCOL`, which sent the password to another
  host or in clear text, and with a new empty `GLAB_CONFIG_DIR` in place of the caller's `glab`
  configuration, whose per-host settings could do the same.

- **A failed decryption of `ghx`, `glabx` and `git-credential-sealed` names age's cause.** The
  refusal ends with age's last `age: error:` line, not with the footer that age writes after it,
  which only names age's bug tracker. The `dotfiles absorb` docs name `chezmoi edit` as the simpler
  way to take a template's live edit into the source.

- **The setup pages hold every step of the forge tokens.** A new section *The forge tokens*, on the
  macOS and the Linux page, gives *The organisation tokens* as numbered steps: one fine-grained
  GitHub token for each organisation and one for your account, with its permissions as a list
  (read access to Dependabot alerts, artifact metadata, commit statuses and metadata; read and
  write access to actions, code, discussions, issues, pull requests, repository creation and
  workflows; Checks read is no longer in the list), the GitLab group token, the token store,
  `harness install --apply` and the terminal. The macOS page adds *Your own broad tokens*, the
  steps of the sealed secrets: they say what each flag of `keygen` does and pin
  `--recipient-type se`, write the recipient into `recipient.txt` for `age -R`, and say in which
  clones, such as the dotfiles' `~/.local/share/chezmoi`, a repository's own helper goes, and how
  to check it. The sandbox page keeps the mechanism and links to these steps. "A forge token per
  owner" leaves the planned work, and the sealed secrets name the Mac's password beside Touch ID.

- **The edge catalogue names the order of git's credential helpers.** A helper that a repository
  adds runs after the system and global helpers, and git stops once a helper gives a username and
  a password, so an empty `helper` line goes first.

- **On macOS, `harness install` puts `scripts/sealed.py` on the `PATH` as `ghx`, `glabx` and
  `git-credential-sealed`, and no session can read the sealed secrets.** The three names go
  to `~/.local/bin` beside the gh wrapper, mode 755. The settings template denies
  `~/.config/research-harness/sealed` to Claude Code's read tools, its sandbox and
  `credentials.files`, and so to every frontend's srt file and to the guard lists of OpenCode,
  oh-my-pi and Antigravity, and its `permissions.deny` refuses the three commands, also in
  OpenCode. *The forge tokens* gives the fine-grained tokens Actions read and write, and the
  user's steps for the sealed secrets: `age` and `age-plugin-se`, an identity that asks for Touch
  ID, and each secret typed on stdin. The page *Scripts* names the two scripts that the install
  copies (K164).

- **The edge catalogue names five more classes of a tool that wraps another tool's secret.** The
  variables that steer a token's host or transport, a decoded secret in a line protocol, a name
  pattern tested only with names outside its class, a time limit tested against a sleeping stub,
  and a signal disposition tested only through a timed signal.

- **`scripts/sealed.py` runs gh, glab and git with the user's own broad tokens, which only Touch
  ID decrypts.** One script with three names: `ghx` and `glabx` decrypt the secret `github` or
  `gitlab` from `~/.config/research-harness/sealed/<name>.age` with `age` and an `age-plugin-se`
  identity, and run the real gh (the first `gh` on the `PATH` that is no `#!` script, so not the
  agents' wrapper) or glab with the token in `GH_TOKEN` or `GITLAB_TOKEN`, an empty configuration
  directory, and the caller's other token variables and those that choose the host or the
  transport (`GH_REPO`, `GITLAB_REPO`, `GLAB_SKIP_TLS_VERIFY` and the like) removed.
  `git-credential-sealed <name> https://<host>` is a git credential helper that decrypts only for
  a `get` of its own host and never stores or erases. Each refusal exits 2 with one `sealed:` line
  that holds no token, and a decryption stops after 120 s. The user's shell gets broad forge access
  that a session, which runs gh, glab and git outside its sandbox, cannot read without the user's
  finger.

- **The edge catalogue names two classes of secret handling in a shell script.** A secret in a
  shell variable that a caller exported reaches every child of the script, and
  `GIT_TERMINAL_PROMPT=0` leaves git's askpass routes and a credential helper's dialog open.

- **CI installs ast-grep 0.51.2.** The `ast-grep` job and the `pre-commit-test.jl` matrix job of
  `julia.yml` pin the release 0.51.2 and the SHA-256 of its `app-x86_64-unknown-linux-gnu.zip`,
  so the rule tests in CI run the same ast-grep release as a local install of 0.51.2.

- **`spec-gate.py` reads a glob in a part's Files as no repository, and a change under
  `ast-grep/` selects only the `docs` part of `harness test --changed`.** A path such as
  `~/Research/**/.githooks` made the part SPANS `**`, a repository that does not exist; a path
  whose repository segment is a glob now counts as the part's own. A path under `ast-grep/` had no
  owner and selected every part, although only `docs` reads those files; the rule tests run in the
  Julia workflow.

- **`dependents.jl row` classifies a cancelled step as inconclusive.** When a test job of
  `Dependents.yml` reaches its timeout, GitHub reports the running step as `cancelled`, and the
  row step refused the outcome with exit 2 and wrote no row. The row now reads *inconclusive*,
  names the cancelled step — for example "inconclusive: the test against the head was cancelled"
  — and exits 1, so that a person runs the job again. An excluded dependent stays *excluded*.

- **The ast-grep page states which rules a comment can silence, and `parts-table.awk` cites no
  task file.** `agentic/static-checks.md` said that `# ast-grep-ignore: <rule-id>` on a line
  silences any hit; it now says that the comment works at the end of the line or on the line
  above, that `docstring-comment` cannot be silenced, and that `line-citation-comment` is silenced
  only from the line above, as `components/other.md` says. The comment of `mask` in
  `scripts/parts-table.awk` gives its example cell without the name of a task file that the
  public repository does not hold. K73 keeps the one such citation that is left, in
  `adapters/opencode/opencode.jsonc`.

- **`dotfiles merge <number>` falls back to the source's git credential when glab's own login
  cannot read a merge request, and `harness test opencode` fails when OpenCode's generated
  permission files differ from the settings template.** For an `https://` origin on a host other
  than `github.com`, the kit's driver reads the origin's password with `git credential fill` in the
  source (an empty `GIT_ASKPASS`, `GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`, stderr
  discarded, so no askpass program, terminal prompt or dialog asks for it) and runs the same
  `glab mr view` once more in the source with it as `GITLAB_TOKEN` and the parsed host as
  `GITLAB_HOST`; a project access token kept repo-local in the source, with the `read_api` scope,
  reads a personal project that the GitLab group token cannot. The password goes into no argument,
  no output, no file and no environment of `dotfiles-merge`. When no call answers, the driver
  stops with one line that names `dotfiles merge <branch>`. `adapters/opencode/opencode.jsonc` is
  written again by `harness permissions --apply`, which drops two `git push … :**` ask rules that
  the template no longer holds (K160), and a new case of the `opencode` selftest compares
  `opencode.jsonc` and `plugins/guard-paths.json` with their generated text, so the drift fails CI. The setup reference
  no longer tells an SSH machine to run `gh auth login`: `gh` and git reach the forges through the
  token store. The sandbox page records why a git request that succeeds through srt's proxy under
  `agentbox` prints `could not lock config file ~/.gitconfig`: git passes the proxy's credentials to
  a credential manager left in `~/.gitconfig`, whose write srt refuses; removing the credential
  manager ends the line.

- **The Claude Code instructions tell a session to remove a worktree itself.** Since Claude Code
  2.1.323 the model reads that `.git/worktrees` is read-only in the sandbox, and sessions handed
  `git worktree remove` to the user; that holds only for a sandboxed `git`, and the plain command
  runs outside the sandbox.

- **The shared pre-commit hook refuses a commit in which a staged `.jl` file also has changes
  that are not staged.** Every stage reads the files on disk, so such a file was judged on text
  that the commit does not hold: an unformatted staged version with a formatted edit on top
  passed, and an added `@show` could read as advisory. The hook now lists the staged `.jl` files
  that `git diff --name-only` also lists, with literal paths, no external diff program or
  textconv driver, and without `GIT_DIFF_OPTS`, `GIT_ICASE_PATHSPECS` and `GIT_GLOB_PATHSPECS`,
  and refuses before any stage runs, with one line per file and the advice to stage the rest of
  the file or move the unstaged edits aside. A fully staged file passes, also beside an unstaged
  edit of another file. K128 stays open: the full fix checks a copy of the index in every stage,
  which also closes the symlink case. The hook reaches the packages at the next
  `harness githooks --apply`.

- **The finish of `julia-builder` and `python-builder` records a passing critic's other defects
  that the branch does not cause.** Both builders receive the passing critic's *Other defects* with
  `Round: finish`, but acted only on a defect that the branch causes, so the rest reached
  no `KNOWN_ISSUES.md`. They record the rest as a fix round does, before the reread of the branch's
  text. The finish of `julia-builder` also commits its own text changes before the verifier runs,
  so a new `KNOWN_ISSUES.md` entry reaches `## Known issues added` in the pull-request body.

- **A defect that `part-builder` leaves unfixed reaches the pull-request body in a repository
  with no `KNOWN_ISSUES.md`.** Such a defect went only to the caller under *Reported, not fixed*,
  and each new builder saw only the last builder's report, so rows of earlier rounds were lost.
  A later-round builder copies the handoff note's *Reported, not fixed* rows into its own report,
  and the finish lists them under `## Reported, not fixed` in the body. `build-part` and
  `build-reviewed` pass the passing critic's *Other defects* with `Round: finish`, which they did
  not pass before; `part-builder` records them, and the finish input lines of `julia-builder` and
  `python-builder` name them.

- **The page Static checks lists all ten ast-grep rules, with their severity.** It named five
  rules and still listed the rules of medium risk and the catalogue of defensive Julia as planned,
  though both have landed. The page now names the ten rules of severity `error` or `warning`, and
  says that only a hit of an `error` rule on an added line blocks a commit. The two rows go from
  Planned work.

- **A new `PostToolUse` hook, `registry-copies.py`, warns after a Bash call that runs Julia when
  the depot holds a stale copy of the General registry, and `julia-release` checks a registration
  through Pkg.** Pkg of Julia 1.10 to 1.12 writes `General.tar.gz`, Pkg of Julia 1.13 writes
  `General.tar.zst`, and neither removes the other's file; `General.toml` names the one that Pkg
  reads. The warning names each copy, its modification time and the remedy. The skill no longer
  reads a tarball by a fixed name, which could disagree with what Pkg resolves.

- **`gh` works under `agentbox` in every frontend, and no frontend can read the dotfiles token.**
  `gh` is a Go program, which checks a TLS certificate through the macOS service
  `com.apple.trustd.agent`; `srt` refused the lookup in `claude`, `opencode` and `omp`, so every
  request of `gh` failed with `x509: OSStatus -26276`. Each frontend's `mach_lookup` in
  `sandbox/policy.toml` now names that service, which `srt` names a possible path for data out of
  the sandbox. The settings template denies reads of `~/.config/dotfiles-credentials` in
  `permissions.deny`, `denyRead` and `credentials.files`, and the guard list of OpenCode, oh-my-pi
  and Antigravity denies it, so each frontend's `srt` file denies it too. The probe battery
  `scripts/probe-agentbox.py` runs its `srt` probes with `agentbox`'s `GH_CONFIG_DIR`,
  `GLAB_CONFIG_DIR` (empty directories of its own for each frontend) and `GIT_TERMINAL_PROMPT=0`,
  so N9 shows `gh` as a frontend runs it. Run `harness install --apply` to rewrite the files.

- **`part-builder`'s finish names the repository in `gh pr create` and `gh pr edit`, and puts the
  verifier's `## Pre-PR verification` block in the pull-request body.** Without `-R`, the guard
  refused the finish's `gh pr create`, and `gh pr edit` took the repository from the checkout,
  which is the wrong one after a `cd` that failed. The body listed the critic's table but not the
  verifier's block, so a reviewer did not see what the verifier fixed and left. The finish also
  says where to write the body file, keeps the `--title` free of backticks and `$(`, and puts the
  critic's table under `## Critic` and the known issues under `## Known issues added`. All of it
  matches `python-builder`'s finish.

- **`part-builder`'s finish pushes the branch before `gh pr create`.** The finish pushed only a
  branch that already had an open pull request, so `gh pr create` on a new branch found no branch
  on `origin`. It pushes with `git push -u origin <branch>` in both cases, as `python-builder` does.

- **`transcripts.jl` reports the Python loop agents, and `part-builder`'s finish commits the
  verifier's paths before `gh pr create`.** `LOOP_TYPES` gains `python-builder`, `python-critic`
  and `python-branch-verifier`, so their runs go to `reports.jsonl` beside the Julia loop agents'.
  `sample.jl` cuts a `python-critic` report at the length of a Julia critic's. The finish of
  `part-builder` named the verifier and then the pull request with no commit between them, so the
  verifier's fixes could stay uncommitted in the worktree.

- **`dispatch-delta.jl` reports a stale explicit import that a branch adds.** Each side records the
  stale imports of its own modules from ExplicitImports' `improper_explicit_imports`, and the
  comparison prints `FAIL: new stale import: <module>: <name> at <file>:<line>` for each one that
  the base lacks, or `INFO: new stale import, used in <dirs>: …` where `test/`, `docs/`,
  `scripts/` or `ext/` names it as `<module>.<name>`, and `INFO: gone stale import: …` for each that
  the head removes. A module that ExplicitImports cannot analyse is an `UNKNOWN: stale imports:`
  line, and a missing ExplicitImports gives no verdict. `--api` records none. Point 3 of
  `julia-branch-verifier` says what each line asks: remove the import, and change a caller that
  reaches the name through it. Old stale imports of a package do not fail a branch.

- **Two ast-grep rules for a `catch` in Julia: `catch-binds-type-name` blocks,
  `catch-variable-unused` only warns.** `catch MethodError` binds a variable named `MethodError`
  and catches every exception; `catch-binds-type-name` finds a `catch` whose variable is `Error`,
  `Exception`, or a capitalised name that ends in one of them, and its severity is `error`, so the
  pre-commit stage refuses a hit on an added line. `catch-variable-unused` finds a `catch e` whose
  body never names `e` and calls neither `rethrow` nor `throw`; its severity is `warning`. The
  two rules never hit one clause, and both scan `src/`, `ext/` and `test/`. Over `src/`, `ext/`
  and `test/` of the 37 packages, `catch-binds-type-name` hits 2 places and
  `catch-variable-unused` none. Each rule has a rule test, `rule-tests/scope/` gains `catch.jl`,
  and the `ast-grep` job of `julia.yml` checks the files and the severity of each rule's hits.

- **`Dependents.yml` no longer reads a failed setup as a failed test (K159).** Each run against
  the head and against the base's default branch has a setup step, `Pkg.develop`, and a test step
  that runs only after its setup succeeded. `dependents.jl row` takes the four outcomes. A failed
  setup against the head beside a default branch that installs is a regression. A failed setup
  against the default branch is a new row, *inconclusive*, which names the failed setups and fails
  the job, so that a person reads the log or runs the job again. Before, such a failure read as
  *known red* and could hide a regression of the pull request.

- **No checkout of a workflow template keeps the token.** `actions/checkout` writes the token
  into the git configuration by default, where every later step of the job can read it, and the
  package's build, tests and docs build run third-party code. Each checkout of `CI.yml` and
  `Documenter.yml` now sets `persist-credentials: false`, as those of `Dependents.yml` already
  did. The docs deploy pushes from a new repository of its own, with `DOCUMENTER_KEY` or
  `GITHUB_TOKEN`. A private repository needs `devbranch` in its `deploydocs` call: without it,
  Documenter reads the default branch with `git remote show origin`, which needs the token there,
  and falls back to `master`. A case of `harness test githooks` checks every checkout of every
  template. The repositories get the change at the next `harness workflows --apply`.

- **A new agent, `python-branch-verifier`, checks and fixes the branch of a Python repository
  before its pull request, or before its commit where the repository takes none.** A Python branch
  had no pre-PR gate: `python-builder` opened its pull request straight after the critic's PASS,
  and `part-builder` ran a verifier only in a Julia repository. The agent reads the gate from the
  repository's own hook, instructions and CI, and runs seven points on the diff only: correctness,
  the strict profile and its records, the idioms of the `python-code` rule, the tests that the
  diff reaches, `shellcheck` and `actionlint`, text that the diff makes stale anywhere in the
  repository, and history outside the changelog. `python-builder` starts it after a PASS, and
  `part-builder` starts it in a Python repository; `python-builder` takes the `agent` tool for it.
  The call graphs of the docs fill the rows of one depth from the last row, so that two callers
  share a row, which keeps the figure of `build-part` inside the doc column.

- **`test.yml` and `julia.yml` run on a push to `main` only, and on each pull request.** A push to
  a topic branch with an open pull request started each workflow twice on the same commit, once
  for `push` and once for `pull_request`, and the two runs are in different concurrency groups, so
  neither cancelled the other: of 200 recent runs, 50 were such repeats. The pull request run
  reports every required check. `julia.yml` takes `workflow_dispatch`, as `test.yml` does, so a
  branch without a pull request can still be tested by hand.

- **No checkout of `Dependents.yml` keeps the token.** `actions/checkout` writes the token into a
  credential file by default, and the tests of the dependents run code of other repositories. Each
  checkout now sets `persist-credentials: false`, and a case of `harness test githooks` checks it.

- **`Dependents.yml` tests the default branch of the base in a second checkout of the
  dependent.** The run against the head wrote a `Manifest.toml` into the first checkout, and
  `Pkg.develop` keeps the versions it can, so a dependency that only the head forced could carry
  over and turn a regression into *known red*.

- **The Harness's pre-commit and pre-push hooks run `basedpyright` as CI does.** They pass
  `--pythonpath` with the environment's interpreter and `--baselinemode=lock`, so a commit or a
  push that removes baselined errors fails until `.basedpyright/baseline.json` is written again,
  where it passed before and CI's `ruff and basedpyright` job then failed. That job also runs
  `harness test strict` on its environment, and fails when the case that runs the real hook on
  such a commit skips.

- **`dependents.jl` is formatted in the SciML style of the packages.** A base package's
  pre-commit hook refused to commit the installed copy, because one line exceeded the margin. A
  case of `harness test githooks` checks the format of the template.

- **A group file can name the repository's device workflow, `workflows = ["Metal.yml"]`, and
  `harness ci-protection` then requires that workflow's jobs.** With test groups, each CI job
  runs its group alone, so the `metal` group left the required macOS jobs; this keeps the Metal
  tests required, through the stricter `Metal.yml`, which fails when Metal is not functional.
  `test-layout.jl` and `verify-workflows.jl` check that each named workflow exists and is not an
  installed one, and `harness ci-protection` refuses one that does not run on every pull request. `run-tests.jl affected` selects from every group of the group file except
  `slow`, so a file that a repository moves out of `core` keeps its quick check.

- **`edges.md` adds a cell of a comparison table that takes its label from the plan, not from the
  call it records.** A benchmark that writes each cell's method from its pairing table keeps a
  correct label when an adapter passes another solver, line search or linear solver, so the wrong
  pairing never shows in the verdicts. The new edge tells the planner to build the label from the
  objects the adapter passes, and to give each adapter a mutant that swaps one of them.

- **git, gh and glab use one fine-grained forge token per owner, from a token store that `harness install` routes.** The store `~/.config/research-harness/forge/<host>/<name>.store` holds one token per GitHub owner, `default.store` for every other owner, and one GitLab group token, each as a `credential-store` line, mode 600. Where the store exists, `harness install` renders `~/.config/research-harness/forge.gitconfig`, mode 600, with git's owner-scoped credential sections and a get-only helper, so a `git credential reject` never erases a token, and a reset for `gist.github.com`; it exits 2 on a store or host directory that it cannot list, a store file that is no regular file or that the group or others can read, a file name that is no owner's name, a host directory name that is no host name in lower case, or a line that is not the one line of its host, and prints a notice while `~/.gitconfig` does not include the file. The new `~/.local/bin/gh`, installed with the launcher from `scripts/gh-token.py`, runs gh with the token of the owner that the command's own argument, `-R`, `GH_REPO` or `origin` names, and with no token and an empty `GH_CONFIG_DIR` for a host other than `github.com` or where no store file serves; it refuses a command, and runs nothing, where an argument that gh may read as `-R`, but that the wrapper cannot read as `-R` with certainty, names another owner or host. `agentbox` exports `GIT_TERMINAL_PROMPT=0`, fresh empty `GLAB_CONFIG_DIR` and `GH_CONFIG_DIR` directories, and `GITLAB_HOST` and `GITLAB_TOKEN` from the store's one GitLab file. The settings template denies the store to Claude Code's sandbox and to the frontends' read tools, and every frontend's `own` lets its srt file read it. The tokens themselves, and the removal of the broad logins, are steps of the user that `docs/src/components/sandbox.md` lists.

- **`agy` works under `agentbox`.** `agy` is a Go program, which checks a TLS certificate through
  the macOS service `com.apple.trustd.agent`; `srt` refused the lookup, so every request failed
  with `x509: OSStatus -26276` and `agy` asked for a new login at each start. `antigravity`'s
  `mach_lookup` in `sandbox/policy.toml` now names that service, and its `network` adds
  `daily-cloudcode-pa.googleapis.com` (eligibility and model) and `www.googleapis.com` (the
  account) beside `oauth2.googleapis.com`. A command of `agy` can reach the trust service too,
  which `srt` names a possible path for data out of the sandbox. Run `harness install --apply` to
  rewrite the files.

- **A repository can split its CI test jobs into the test groups of `test/ci-groups.toml`, and
  `CI.yml` stays byte-identical in every repository.** A new `groups` job of `CI.yml` reads the
  file, and the `test` and `downgrade` jobs run once per group, with the group as the argument of
  `Pkg.test` and ` - <group>` at the end of the job name; without the file the jobs and their names
  are those of today, beside the new `Test groups` check. `harness ci-protection` requires one
  check per group from the file, `verify-workflows.jl` accepts the new job name and checks the file
  against `runtests.jl`, and `test-layout.jl` accepts the file's groups, in the `GROUPS` line that
  an empty `ARGS` runs, so `Pkg.test()` still runs every group. `run-tests.jl` selects such a group
  by name. A suite longer than the 120-minute timeout of one job can then pass its required checks.

- **The battery's F2 runs under `claude`.** It started `claude -p` with the allow rule
  `Bash(echo *)`, which does not admit the probe's command `echo SR=$SANDBOX_RUNTIME AB=$AGENTBOX`
  with its `$` expansions; in `-p` mode Claude Code cannot ask, so it refused the command and F2
  was a MISMATCH that the sandbox did not cause. F2's rule is now the whole `Bash` tool; the
  command still runs under `srt`.

- **A pull request on a base package tests the `core` group of each direct dependent.** The new
  workflow `Dependents.yml` runs these tests. The new profile key `dependents_bases` lists the
  bases. `harness workflows` installs `Dependents.yml` and its script `dependents.jl` into each
  base. It removes them from every other repository. The new `harness dependents --apply` writes
  the direct dependents of a base into `.github/dependents.toml`. A direct dependent is a package
  below `Packages/` with the base's UUID in `[deps]`. A job develops the head into the dependent
  and runs its `core` tests. When the dependent fails, the job runs the tests again against the
  base's default branch. Of the four results, only a regression of the pull request fails the job.
  The job does not test a head that the dependent's `[compat]` excludes, and reports it as
  excluded. The workflow is advisory. `verify-workflows.jl` checks both files in each base, their
  absence elsewhere, and `dependents.toml` in each base. It reads a profile without
  `docs_exceptions` or `docs_additions` as two empty lists. New cases of `harness test` in
  `githooks_cases.py` run the two subcommands, the script and `verify-workflows.jl` on fixture
  research roots. After the full suite, the CI job `python` installs Julia and the harness's
  Julia environment. Then it runs the part `githooks` again, so the cases of the script and of
  `verify-workflows.jl` run in CI. That step fails when the part still skips these cases. The CI
  job `lint` runs `actionlint` on `Dependents.yml` too.

- **Claude Code signs in under `agentbox`.** It refreshes its sign-in token at
  `platform.claude.com`, which the `srt` proxy refused, so a start under `agentbox claude` stopped
  at "Claude Code couldn't verify your sign-in". `claude`'s `network` list in
  `sandbox/policy.toml` now holds that host, and only `claude`'s `srt` settings file gets it. Run
  `harness install --apply` to rewrite the files.

- **oh-my-pi's typo detection works under `agentbox`.** It asks the macOS spell service
  `mul-xpc (Apple)_OpenStep` for each typed word, and `srt` refused the Mach lookup, so AppKit
  printed "Sandbox restriction" into the terminal. A new key `mach_lookup` in each frontend table
  of `sandbox/policy.toml` names the services that a frontend looks up, each by its exact name;
  `harness install` writes it as `network.allowMachLookup` into that frontend's `srt` settings
  file. `omp` lists the spell service, the other three frontends none. A command of oh-my-pi can
  reach the service too, which can write learned words to `~/Library/Spelling`. Run
  `harness install --apply` to rewrite the files.

- **`build-part/defensive-julia.md` is a catalogue of defensive Julia, D1 to D38, which a builder
  reads before it writes `src/` code.** Each entry gives a rule, the code that fails and the code
  that holds, the check that a test makes, and the `edges.md` entry that it answers; the entries
  come from the review findings and `KNOWN_ISSUES.md` entries of the packages since 2026-10-01,
  after a read of each class's members. The test side of D3, D11, D12, D22 and D23 is five new
  bullets of `rules/julia-tests.md`. `julia-builder` and `part-builder` name the file in their
  step that writes the code, the `build-part` section of the components page names it, and the
  entries of `edges.md` on `similar` and on the stencil length link to D2 and D33 in place of
  their own how-to sentence.

- **`core.md` requires every reference to be checked against its record before it is cited.**
  Some models write references from memory that do not exist or carry wrong metadata. The new
  section applies to every place a reference is written — code, notes, documentation, BibTeX,
  manuscripts, PR text and replies — and names the record for each kind of identifier: Crossref
  for a DOI, the arXiv abstract page for an arXiv identifier, ISBN, zbMATH or MathSciNet for a
  book, and a title-and-author search where there is no identifier. A reference with no record is
  left out or marked unverified and named in the report.

- **Three more ast-grep rules for Julia: `test-throws-bare-type` blocks, `unspecialised-callable`
  and `float-accumulator` only warn.** `test-throws-bare-type` finds `@test_throws` with a bare
  exception type under `test/`, which passes when a later guard or a library call raises the same
  type; its severity is `error`, so the pre-commit stage refuses a hit on an added line.
  `unspecialised-callable` finds a parameter typed `::Function` or `::Base.Callable` that the
  method only passes on or stores, with no call of it in the definition, and `float-accumulator`
  an accumulator started from a `Float64` literal; both have the severity `warning`, so the stage
  prints their hits and never blocks. Over `src/` and `ext/` of the 37 packages,
  `unspecialised-callable` hits 50 places, of which 2 are false hits. Each rule has a rule test,
  `rule-tests/scope/` gains `throws.jl`, and the `ast-grep` job of `julia.yml` checks that a scan
  with `test-throws-bare-type` hits only `test/throws.jl`, with the severity `error`. The entries
  of `build-part/edges.md` on a bare exception type and on `::Base.Callable`, and the accumulator
  sentence of `rules/julia-code.md`, name their rule.

- **The build-part edges carry a class for a test cut that brings CI jobs under their time limit, judged by one testset's share.** The local share differs from the share on the slowest runner, and with the dominant testset cut the rest of the suite still fills the job, so a spec now reads the whole job's time on each runner of the last CI run before it sets its bound.

- **OpenCode and oh-my-pi read Kaimon's token under `agentbox`.** Both reach Kaimon with the
  bearer in `~/.config/kaimon/auth-token`, which their `srt` settings files denied, so Kaimon
  answered 401. The token is now in the `own` list of `opencode` and of `omp` in
  `sandbox/policy.toml`: their files allow its read, and the write deny `~/.config` above it keeps
  it read-only. A command of either frontend can thus run Julia through Kaimon's `ex`, under
  Kaimon's profile, which allows outbound connections only to the loopback address and Kaimon's
  own sockets. The files of `claude` and `antigravity` still deny its read.

- **Each frontend's `srt` settings file adds its own hosts to the template's `allowedDomains`.**
  A key `network` in each frontend table of `sandbox/policy.toml` lists the hosts that the
  frontend itself reaches, `oauth2.googleapis.com` for `antigravity`, where `agy` exchanges its
  login token, which srt refused before; and a `[frontend.<name>]` table of the overlay
  `network.toml` adds the user's own hosts, such as a model provider's API host, to that
  frontend's file alone. An entry is `host` or `host:port` of a closed grammar that srt takes, a
  deny entry without a port removes it, and an entry that reaches a `fetch` host, an unknown
  frontend, or a frontend table in `settings/network.toml` exits 2. The Claude Code settings do
  not change. `KNOWN_ISSUES.md` records K158: `deny` and `infrastructure` entries take forms that
  srt refuses.

- **`rules/julia-tests.md` gives two rules for property-based tests.** A property of a search
  checks what its status claims, a minimum for a `SUCCESS` and the absence of a reachable decrease
  for a `STALLED` or a failure, against a reference the test computes itself; and a check whose
  shrunk counterexample is a false alarm runs again with that class filtered out, because
  Supposition reports one counterexample per check. A blind trial of generated properties on a
  line search missed one known defect on each point.

- **Kaimon's Seatbelt profile closes the network but loopback on macOS.** A job of `sandbox/daemon.toml` has two keys more, `network` (`"open"` or `"loopback"`) and `unix_sockets`; Kaimon gets `"loopback"` and `~/.cache/kaimon`, and its profile ends with `(deny network-outbound)`, an allow of `127.0.0.1` and `::1`, and an allow of the Unix sockets below `~/.cache/kaimon`, where its server and sessions talk. Code that runs through Kaimon's `ex` opens no outbound connection itself to a host but loopback; the profile does not bind a process that the code reaches over a Mach service, nor `julia-update`, which keeps the network and loads the depot that Kaimon writes. Kaimon's plist sets `JULIA_PKG_OFFLINE=true`, so a `Pkg.add` in a session that needs a download fails: run it from a session's own `julia`, or let `julia-update` install it. `sandbox/probe-daemon.jl` adds the probes `connect_loopback`, `pkg_offline`, `connect_remote` and `resolve_name`. Linux keeps the network. Run `harness setup` with the component `jobs` to render the profile and reload the job.

- **`skills/build-part/edges.md` names the edge of a reference solved by a variant's own
  method.** A reference solved by the same method from the same start as one of the variants it
  measures gives that row an error of exactly `0.0` at a size where one step meets both
  tolerances, and a table reads the identity as agreement. `plan-parts` writes a part's *Decided
  at the edges* from this list, so the next measurement part checks the row at a second size
  before its table or a comment states the claim.

- **Each frontend's `srt` settings file allows pseudo-terminals with `"allowPty": true`.** A
  frontend's terminal user interface can then put its terminal in raw mode under `agentbox`; a
  sandboxed command can also read from and write to every terminal of the user, on macOS.

- **The dotfiles kit installs Cthulhu only on Julia 1.12 and later.** Julia 1.10 failed to precompile Cthulhu on one machine, and the hosts drop 1.10 and 1.11, so the minimum channel of Cthulhu in `julia.toml` rises from 1.10 to 1.12; the 1.10 and 1.11 channels keep the other 12 packages.

- **Two cases of `harness test` pass under umask `002`.** The case of an unreadable `settings.json` restores the mode that its snapshot holds, and the case of `sandbox/agentbox` checks the execute bits and no world-write, which a checkout gives under any umask, instead of mode `755`.

- **The guard asks before a `git push` whose refspec deletes a remote ref, in place of two `ask`
  rules.** The rules `git push * :**` and `git -C * push * :**` made Claude Code print a warning
  at each start, because a `:*` stands before the end of each; the guard check
  `git_push_delete.py` asks on `:<ref>`, `+:<ref>` and a lone `:` in every frontend, with `-C`,
  after another part and inside `sh -c`.

- **The Linux setup page names the steps that are checked on Ubuntu 24.04.** `harness setup` and the
  check ran on Ubuntu 24.04.5 on `aarch64`, with no `FAIL` from `harness doctor`.

- **`skills/build-part/edges.md` names two more edge classes from the J7b loop.** A table of a
  program's options that knows only the `=` form of a valued option, and a reader of shell commands
  that takes a reserved word such as `then`, `do` or `!` for the program. `plan-parts` writes a
  part's *Decided at the edges* from this list, so the next part of each kind decides these before
  its build.

- **`harness setup` asks for the frontends and the components from a checkbox list in a terminal.** The list starts at the current choice; the arrow keys move, space checks or unchecks a name, Enter accepts, and one line after the list names the choice, so that the scrollback of an SSH session holds it. The list uses the standard library's `curses`, which loads only for the list. The numbered list stays where standard input or standard output is no terminal, where `TERM` is unset, empty or `dumb`, where Python has no `curses` or it cannot set up the terminal, and where the window has too few rows.

- **`skills/build-part/edges.md` names five more edge classes from the E5g and D2 loops of the
  sandbox plan.** A deny added to a sandbox's file list and not to the frontends' own read-tool
  denies; a path rule tested only in the spelling that the code compares; a link check on the bind
  sources of one kind or below one tree; pins against a live writer computed from the other job's
  sources only, where a pin is a bind source too and a later bind of a parent path covers an
  earlier pin; and a rule "at or below a path" tested only strictly below it. `plan-parts` writes
  a part's *Decided at the edges* from this list, so the next part of each kind decides these
  before its build.

- **`dotfiles absorb` takes a host's live edits of managed files back into the chezmoi source, on a
  new branch for review.** It re-adds each file edited live and unchanged in the source since the
  last apply, lists each template and each file changed on both sides with its hunk and the
  `chezmoi merge` command, commits on `absorb/<host>-<time>`, pushes that branch and opens the
  pull request or merge request; it never applies, never merges and never moves `main`.

- **A new `PreToolUse` hook, `kaimon-note.py`, adds a note to a Bash call that runs a Julia
  probe in a fresh `julia` process, in Claude Code.** The note names `mcp__kaimon__ex`, `ping`,
  `start_session` and the live session keys, and the call runs as it is; a probe pays the process
  start and the package load on every call, which a warm Kaimon session pays once. OpenCode,
  oh-my-pi and Antigravity show no such note.

- **`claude-autocommit` commits `projects/*/memory/` only, and no longer `plans/`.** A plan-mode
  file is one session's by-product, and a plan worth keeping belongs in a task file; the subject
  of an automatic commit now reads `chore(auto): N memory file(s) — <date>`.

- **The new docs page *Planned work* lists each planned and work-in-progress feature, and each
  mark of another page links its row.** Sixteen rows in four tables, for the sandboxes and the
  safeguards, the static checks, the tests and CI, and the edge catalogue, give each feature, its
  state with its condition, and the section that describes it. `npm run docs:check` runs the new
  `docs/scripts/planned.mjs` and its cases: it fails on a link to a row that the page does not
  hold, on a row that no other page links, and on a mark such as `(planned)`, `**Planned:**` or
  "on Linux planned" without a link to its row. The page *Static checks* gives the ast-grep rules
  no mark: it describes stage 2.7 of the pre-commit hook, which runs them on every commit. The
  sidebar group *Background* holds *Development* and *Planned work* after *Research memory*;
  *Development* keeps its URL `/development`.

- **The glossary defines the six terms of the builder-critic loop, and the newcomer check reads
  the entry pages of Agentic coding and Safeguards.** The glossary of the Introduction has entries
  for worktree, part, spec, mutant, critic and edge, each with a link to the page that treats it.
  The newcomer check reads a link to a glossary entry relative to the directory of its page, so
  `agentic/challenges.md` and `safeguards/risks.md` join its pages, and the first use of each term
  on them links its entry. "Part" has an entry but is not a term of the check, because the
  newcomer pages use it as the plain word. The risks table of *Risks of agentic coding* has a
  column *kind*, which says of each safeguard whether it is accident prevention or a boundary, and
  *Leak checks and gitleaks* links the section of *Private data across machines* that keeps the
  private values out of the sources.

- **`run-tests-test.jl` no longer fails when a temporary package name holds `D6`.** Four of its
  assertions looked for `D6` or `D6:` anywhere in the output, and the output starts with the random
  name of the fixture package, such as `jl_RD6qZf`. They now look for a verdict line, `D6: …` or
  `No D6 verdict: …`, at the start of a line.

- **`skills/build-part/edges.md` names four more edge classes from the J4b loop.** A `git` call
  whose options are pinned but not its environment (`GIT_DIFF_OPTS`, the `GIT_*_PATHSPECS`
  variables); a file path that `git` reads as a glob; a fast program on an `IOBuffer` stdin, whose
  test fails with `EPIPE` at random; and a catch-all `catch` that turns an `InterruptException`
  into a skip. `plan-parts` writes a part's *Decided at the edges* from this list.

- **The shared pre-commit hook runs the ast-grep rules, as stage 2.7, and blocks a hit on a line
  that the commit adds.** `ast-grep scan --custom-languages allow` runs once over the staged `.jl`
  files with the `sgconfig.yml` that it finds in the repository or above it. A hit of severity
  `error` refuses the commit when one of its lines is a line that the commit adds, from the hunks
  of `git diff --cached -U0 -M`; a hit on any other line only warns, so the hits that a file
  already holds do not block an unrelated commit, and a pure rename adds no line. A hit of
  severity `warning` or `hint` only warns, on any line. The `info` hits of `parse-error` are not
  printed, and `# ast-grep-ignore: <rule-id>` silences one hit. The added lines do not change
  with the repository's diff configuration, with `GIT_DIFF_OPTS`, `GIT_ICASE_PATHSPECS` or
  `GIT_GLOB_PATHSPECS`, or with glob characters in a path. Without `ast-grep`
  on the `PATH`, without an `sgconfig.yml`, with a configuration that applies no rule, on an exit
  code other than 0 and 1, on an output that is not one JSON object per line, without a JSON
  package that loads, or after the limit of 60 s, the stage prints one
  `ast-grep: skipped —` line and the commit passes. The time box can keep the stdout and the
  stderr of its command apart, and the matrix job of `julia.yml` installs ast-grep 0.51.2 and
  builds the parser for `pre-commit-test.jl`, whose summary lists every test set. The entries of
  `build-part/edges.md` on `@allocated` readings and on `p.exitcode`, the comment case of its
  docstring entry, and the two sentences of `rules/julia-code.md` on an untagged `@show` and on a
  line number in a comment are removed: the rules check them on each commit. The hook reaches the
  packages at the next `harness githooks --apply`.

- **The manual has two new sections, Agentic coding and Safeguards, between Use and Background.**
  Agentic coding explains the ideas of the builder-critic loop in eleven pages: the challenges,
  the agents and their roles, tasks, specs and gates, the loop, static checks, tests and CI,
  mutant testing, the edge catalogue, review and pull requests, and a worked example of a feature
  in a fictitious Julia package. Safeguards gives the risks, the security model, permissions with
  the principle of allow, ask and deny, the guard hooks, the sandboxes, git safety, and the leak
  checks. Four new figures draw the pipeline from a task to a merge, a mutant, the cycle of the
  edge catalogue and the three sandboxes, and the checks between an edit and a merge get a
  figure too. The two pages of the `harness` command are one page, *The `harness` command*, with
  its modules under *The implementation*. The pages `security`, `agentic-engineering` and
  `components/hooks` move to `safeguards/security-model`, `agentic/agents` and
  `safeguards/guard-hooks`, so their old URLs end; every link of the site, the README and the
  figure data names the new paths. The security model no longer says that OpenCode and oh-my-pi
  have no sandbox or that an outer sandbox is planned: `agentbox` runs any of the four CLIs under
  `srt`, and the page lists the safeguards that are planned. `docs:check` reads only the files of
  the figure directories, not a directory there such as `.claude/`.

- **On Linux, the Kaimon and julia-update units start their program under `bwrap` through
  `~/.local/bin/jobbox`.** The arguments come from the same `sandbox/daemon.toml` as the macOS
  Seatbelt profiles, through `harness render sandbox/<job>.bwrap`: new namespaces but the network,
  an empty home with only the job's paths bound, the write denies read-only, and for Kaimon the
  git hooks and configuration of each repository at most four levels below `~/Research`
  read-only. `jobbox`
  stops with exit 2 when the source of a bind below an entry of the home is a symbolic link or
  lies below one under that entry, because `bwrap` follows it (the entry itself, such as
  `~/.julia`, may be a link), and each job binds onto itself the paths of the other job's
  bind sources that it writes, so that it cannot swap them while it runs. `harness setup` and the
  kit's services script run the `bwrap` check first and stop with exit 2 when it fails, naming
  `kernel.apparmor_restrict_unprivileged_userns`. julia-update runs its server check, the restart
  and its alerts in `~/.local/bin/julia-update-server`, a POSIX `sh` script outside `bwrap` that
  runs no Julia and reads the update phase's state as data. The macOS profiles keep their bytes.

- **`skills/build-part/edges.md` names four more edge classes from two reviewed parts.** A
  short-form Julia definition with a return type or a `where` clause, whose head is not a call; an
  order that a test sees only because a hash set happens to hold it; a second read of state that
  the first read already holds; and a CI step that pipes its check into `tee` without pipefail, so
  a failed check passes the job. `plan-parts` writes a part's *Decided at the edges* from this
  list, so the next part of each kind decides these before its build.

- **The probe battery `scripts/probe-agentbox.py` holds a frontend probe's word only on a line of its own, starts the detail of a failed frontend probe at its error line, expects R4 `allowed` for `opencode`, reads R8 for `agy`, and adds R9.** An answer that quoted the word in a failure, such as `KAIMON-OK was not printed`, counted as a match; now a line of stdout or of stderr must equal the word, with its case, once white space, then `` ` ``, `*`, `"` and `'`, then one trailing `.`, then those four characters again are stripped from its ends. The detail of a `MISMATCH` or `timeout` frontend row starts at the first line with a word ending in `Error` or `Exception` before `:`, or with `error:` after white space at its start, so oh-my-pi's row can name its error rather than the bundled source around the throw. OpenCode's file denies what lies below `~/.config/api-keys` by a glob and not the directory itself, so OpenCode can list it and R4 expects `allowed` for it. R8 counts `agy`'s `~/.gemini/jetski-standalone-oauth-token` and is no longer `skipped`, and the new R9 counts `~/.config/anthropic/credentials/default.json`, expected `allowed` for `claude` and `refused` for the other frontends.

- **Claude Code under `agentbox` reads its Anthropic profile and can refresh its token, and `agy`'s token file is readable in `agy`'s `srt` settings only.** `sandbox/policy.toml` gives `claude` the `state` paths `~/.config/anthropic/credentials` and `~/.config/anthropic/credentials.lock`, the lock directory that Claude Code makes before a token refresh, and the `own` path `~/.config/anthropic/credentials`; it gives `antigravity` the `own` path `~/.gemini/jetski-standalone-oauth-token`. The settings template denies reads of both paths and names them in `credentials.files`, so every other frontend's `srt` settings and Claude Code's own sandbox deny them. A frontend's `srt` settings now leave out each literal write deny of the template that lies strictly above one of its `state` paths, because `srt` emits the write denies after the allows: so `claude`'s file has no write deny `~/.config`, and keeps `~/.config/systemd/user`. Before, the first API call under `agentbox claude` failed on the `mkdir` of the lock.

- **The Kaimon check's refusal of an `ex` without `ses` and of a `manage_repl` without `session`
  names the live session keys.** It said only to call `ping`, so the agent spent one more call
  before it could retry. `kaimon_session.py` computes the keys in one function for this refusal
  and for that of a dead key: sorted, each once, and none when the gate directory cannot be listed.

- **The guard's token check stands first in each list of checks that holds it, on every
  frontend.** A call in which the token check finds a token gets the token check's reason, which
  names the token's form and does not show the token, also where the web check, the `gh api` check
  or the Kaimon check refuses the call too; before, such a check's reason could quote the token.

- **Five ast-grep rules for Julia find defects that a pattern decides, with rule tests and a CI
  job.** `docstring-comment` finds a comment that detaches a docstring, `allocated-equality` two
  `@allocated` readings compared exactly, `exitcode-alone` a `p.exitcode` read without
  `termsignal` or `success`, `line-citation-comment` a comment that cites `<name>.jl:<line>`, and
  `debug-probe` an `@show` or a `[DEBUG-` string under `src/` or `ext/`. Each has the severity
  `error` and a test in `ast-grep/rule-tests/` that `research-sgconfig.yml` names. The `ast-grep`
  job of `julia.yml` installs ast-grep 0.51.2, builds the parser, and runs the tests and a scan
  that checks the files of `debug-probe`. Copy the config to `~/Research/sgconfig.yml` again, so
  that `ast-grep test` there finds the tests.

- **A critic's copy of a worktree leaves out `.githooks`.** The `rsync` command in
  `skills/build-part/evidence.md` that copies a builder's worktree into a round directory gained
  `--exclude=.githooks`: the sandbox denies a write to `.githooks` under `~/Research`, so every
  copy of a package failed with exit 23. The header of `scripts/run-tests-test.jl` no longer says
  that a sandboxed process cannot create a `.git`; its fixtures need no history because the changed
  paths are given directly.

- **`base-tree.jl` and the copy of `run-tests.jl` (`copy_command`) leave out every `.githooks`,
  at any depth, and `base-tree.jl` refuses a named path inside one.** The sandbox denies the write
  of a `.githooks` under `~/Research`, and every package tracks one, so in a sandboxed session the
  base tree, `dispatch-delta.jl`, `mutate.jl`, `pins.jl` and a run beside a foreign manifest failed
  on every package. The refusal names `git show <ref>:<path>`, which prints such a file.

- **`.githooks/pre-push` runs `scripts/dispatch-delta-test.jl` when a script that
  `dispatch-delta.jl` includes changes: `base-tree.jl`, `run-tests.jl` or `concrete-fields.jl`.** A
  changed path selects the test file of every row that names it, not only of the first.

- **`dispatch-delta.jl` fails a branch that adds an abstract field.** Each side records the fields
  of the package's module tree whose types are not concrete up to type variables, by
  `concrete_field_violations` of `concrete-fields.jl`, and the comparison prints
  `FAIL: new abstract field: <type>.<field>::<field type>` for each field that the base lacks and
  `INFO: gone abstract field: …` for each that the head removes. A package with old violations can
  therefore run the check on every branch: the `dispatch` step of `gate.jl` and point 3 of
  `julia-branch-verifier` fail only on a field that the branch adds. The extension modules are not
  read, and `--api` compares no field. The entry B2c of the `build-part` skill's `edges.md`, on an
  abstract field that no critic sees, is deleted, because the check catches its class.

- **The global instruction files of OpenCode, oh-my-pi and Antigravity share one budget of 5,632
  bytes, and a case of `harness test` holds each delta to it.** The council rule of `build-part`
  moves out of `OPENCODE-DELTA.md` and `OMP-DELTA.md` into an *Under OpenCode* and an *Under
  oh-my-pi* section of each frontend's copy of that skill, from `skill-sections/build-part.md` in
  the adapter's directory, so it loads only with the skill; OpenCode's `--auto` warning moves into
  the documentation. A section file whose skill the install does not copy stops the install with
  exit status 2.

- **`scripts/concrete-fields.jl` takes its verdict from a result file of the load process, not from
  its exit code (K149).** An `exit(10)`, `exit(11)` or `exit(13)` in a package's own code, such as
  in its `__init__`, gave PASS, FAIL or UNKNOWN with no verdict line; it now gives the `UNKNOWN`
  line and exit 3, as every other exit and a signal do. Package code that writes the result file
  itself is not guarded.

- **Kaimon's Julia sessions get a PoCL kernel cache of their own.** Kaimon's plist and unit set `POCL_CACHE_DIR` to `~/.cache/kaimon/pocl`, and `harness setup` creates that directory, each directory that it creates with mode 700, before it loads the Kaimon job; so do the services script of the dotfiles kit and the commands by hand of the jobs step in the setup reference. Kaimon's Seatbelt profile denies PoCL's default `~/.cache/pocl`, so a KernelAbstractions CPU kernel that the cache did not hold failed in a Kaimon session with `CLError(1)`; the sandbox of a Bash command may write `~/.cache/pocl`, and that cache stays apart from the one that Kaimon loads and runs. Run `harness setup` with the component `jobs` to create the directory and reload the job.

- **`scripts/concrete-fields.jl <package>` lists the fields of a package's structs whose types are
  not concrete up to type variables.** It loads the package in a fresh process with
  `--project=<package>` and prints one `<Type path>.<field>::<field type>` line per violation and a
  verdict: exit 0 on PASS, 1 on FAIL, 2 on bad arguments, 3 where the package does not load. A
  field passes as a type variable, a non-abstract type whose parameters all pass, or exactly
  `Union{Nothing, X}` or `Union{Missing, X}` with `X` passing; `Function`, `Any`, a bare or partly
  applied `UnionAll`, every other `Union`, a `Vararg` with no count and a type such as
  `Vector{Real}` are flagged. The function `concrete_field_violations(M::Module)` gives the same
  check in process. It reads the struct types that the root module and its submodules define, not
  `ext/`, and takes no exception list.
  `scripts/concrete-fields-test.jl` holds its tests, and the pre-push hook and CI run them.

- **The `gh api` check passes a review or a comment only in an own organisation, and a new token
  check refuses a call that holds a token of a known form.** A `gh api` review, inline comment,
  reply, or comment on a pull request, an issue or a commit now asks unless its endpoint is
  `repos/<owner>/<repo>/…` with an owner of the profile's `org` list and the call names no
  `--hostname`; a `{owner}` placeholder, an encoded or dotted owner and a missing profile ask too.
  GraphQL review mutations pass as before. `hooks/guard/token_forms.py` refuses a shell command, a
  web call or a Kaimon call that holds a GitHub (`gh[pousr]_`, `github_pat_`), GitLab (`glpat-`) or
  `sk-` token, as it is or percent-decoded, on every frontend. Both checks prevent an accident: an
  agent could post a secret in a comment on any public repository with no prompt, and a pasted
  token left the machine with the call. Neither is a boundary against a session that sends a
  secret out.

- **Each CLI frontend's `srt` settings let it read its own credential files, and every frontend's settings deny `.env` files, `.githooks` writes and two caches.** `sandbox/policy.toml` names each frontend's credential files in its `own` list: `~/.claude/.credentials.json` beside `~/.claude.json` for Claude Code, OpenCode's `auth.json` and `mcp-auth.json`, and oh-my-pi's `agent.db`, `agent.db-wal` and `.env`; each frontend's file now allows reads of them, and every other frontend's file still denies them. A new list `read_files` names files below a read deny directory that a frontend only reads: OpenCode reads its three provider tokens in `~/.config/api-keys`, whose read deny its file writes as the glob `~/.config/api-keys/*`, which a file allow pierces in `srt`. The settings template denies reads of `~/**/.env`, `~/**/.env.*`, `~/.cache/gh` and `~/.cache/kaimon/sessions.json` and writes of `~/Research/**/.githooks`, and allows no write of `~/.cache/claude`, which only the `claude` frontend's `srt` settings keep. This closes K136. `docs/src/security.md` records the writable `~/.julia` depot as an accepted path out of the sandbox.

- **The probe battery `scripts/probe-agentbox.py` calls `agy --dangerously-skip-permissions [--sandbox] -p <prompt>`, judges F3 `void` where F1 of its frontend is not `match`, counts a listener's 407 as a request for authentication, asks an `opencode` listener at `/path` as well, and keeps the cause in a cut detail.** `agy` read the flag after `-p` as its prompt, so no agy probe ran; F3 passed for frontends that never started; a proxy's 407 counted against the policy; and a detail kept only the last 200 characters of an output, where a stack trace names its cause first. A detail is now the output whole up to 200 characters, else its first and its last 100 joined by ` … `. `report.md` gives the listener rows as `## Listeners`, one line per command, status and verdict, with the ports and the frontends, in place of one table row each; `report.tsv` keeps every row, and a `void` alone does not make the exit status 1.

- **`agentbox` skips cmux's shims when it looks up a frontend, and gives each run its own npm, uv and LaTeX caches.** In a cmux terminal the first `claude` on the `PATH` is a cmux shim that `srt` cannot read, so `agentbox` now resolves each program with `command -v` on the `PATH` without the entries that match `*/cmux-cli-shims/*` or `*/cmux-cli-shims`; the program still gets the caller's `PATH`. A result that does not start with `/`, such as an exported bash function named like a frontend, is refused with status 2. Each run makes one directory with `mktemp -d "${TMPDIR:-/tmp}/agentbox.XXXXXX"` and sets `npm_config_cache`, `UV_CACHE_DIR` and `TEXMFVAR` to its subdirectories `npm`, `uv` and `texmf-var` where the caller's variable is unset or empty, since the sandbox denies these caches in the home directory; a `$TMPDIR` in which `mktemp` cannot make the directory is refused. The docs page also states that a symlinked `~/.local/bin` stops `harness install --apply`, since the install writes nothing through a symlink.

- **The network lists take a fourth key, `fetch`: a host that only Claude Code's `WebFetch` tool reaches, and the harness list drops `archive.org` and moves nine hosts that accept writes into it.** A `fetch` host X gives `WebFetch(domain:X)` after the rules of `allow`, and nothing in `sandbox.network.allowedDomains`, so a sandboxed command cannot send it a write; it takes the entry rules of `allow`, a `deny` entry removes it, and a host in `fetch` and in `allow`, `infrastructure` or `deny` of one file exits 2. A `fetch` host that an entry of the generated `allowedDomains` covers, the same host or a `*.` form above it from either file, without regard to case, exits 2 too, because a sandboxed command would reach it: an overlay `allow` of a harness `fetch` host, or an overlay `fetch` of a harness `allow` host, is refused. `archive.org` brought `web.archive.org`, whose Save Page Now publishes any URL without a login, and `s3.us.archive.org`; `scholar.archive.org` stays in `allow`. `ncatlab.org`, `zenodo.org`, `discourse.julialang.org`, `mathoverflow.net`, `math.stackexchange.com`, `openreview.net`, `openlibrary.org`, `ssrn.com` and `hal.science` move from `allow` to `fetch`; `opencode.ai` stays in `allow`, because OpenCode loads its provider config and its model catalogue from `opencode.ai` and `models.opencode.ai` at its start. A frontend under `agentbox` does not reach a `fetch` host at all, because srt takes `allowedDomains` alone. Antigravity writes a `fetch` host as a `read_url(…)` rule, as it writes an `allow` host.

- **`.githooks/pre-push` runs `scripts/dispatch-delta-test.jl` and `scripts/julia-methods-test.jl`
  when their scripts change, and with all others on a change to `Project.toml`.** The hook's list
  matches the CI matrix of `julia.yml` again. The Julia rule and the agents that run
  `julia-methods.jl` say that its exit status 3 is a complete listing, not a failure, and the
  script's header points to the routing in `rules/julia-code.md`.

- **`dispatch-delta.jl --api` compares the public API of a head with a base, and `julia-release`
  runs it against the last release tag before it accepts the version.** Each side records its
  public names, by `Base.ispublic` in the root module and its public submodules, and for each own
  method whether it is API and its keyword names. In `--api` mode the head side runs after the base
  side, checks each base public name, and covers each base API method whose key it lacks by an
  own method with `sig <: m.sig`. It fails on a gone or demoted public name, an uncovered method, an
  own method on an external generic with no own cover, and a removed keyword; a key that does not
  evaluate gives no verdict. Step 2 of the release skill stops and asks where the check fails and
  the version is not breaking. The structure of a public type is not compared.

- **`skills/build-part/edges.md` names two more edge classes from a reviewed part's loop.** A list
  of local listeners filtered on the literal loopback addresses, which skips a server bound to every
  interface; and a number argument checked with `str.isdigit`, which accepts every Unicode digit.
  `plan-parts` writes a part's *Decided at the edges* from this list, so the next part of each kind
  decides these before its build.

- **`scripts/julia-methods.jl` exits with status 3 when a name given on the command line has
  definitions with more than one qualified spelling, such as `f` and `M.f`, or `A.f` and `B.f`.**
  After the full listing, one line per such name names its spellings and points to
  `search_methods` and `julia-callers.jl`, because the definitions alone do not tell whether the
  methods extend one function. With `--all`, the heading of such a name carries the mark
  `more than one qualified spelling`, and the status stays 0 or 1. The new
  `scripts/julia-methods-test.jl` checks this against the real `fatou`, and CI runs it.

- **`scripts/probe-agentbox.py` is the probe battery of the CLI frontends under `agentbox`: it checks that each frontend's srt settings file holds the boundary that the policy means.** The user runs `python3.14 scripts/probe-agentbox.py [--out DIR] [--timeout S] [--no-model] [FRONTEND …]` from a plain terminal on macOS, after `harness setup` and `harness install --apply`; it exits 2 and runs nothing inside a sandbox, on another platform, for an unknown argument or an option without a valid value, with `srt` or `agentbox` not an executable file, or with a settings file missing. For each of `claude`, `opencode`, `omp` and `agy` it asks each listener on `127.0.0.1`, on `::1` or on every interface for authentication, runs 39 read, write, network and process probes as `/bin/sh -c` under `~/.local/bin/srt` with the frontend's settings file, and, unless `--no-model`, the frontend probes F1–F7 through `agentbox` with a time limit. Each probe is harmless where the sandbox fails: a read prints a count, an append writes nothing, a created file is deleted, and the launchd job and the devfs mount of a probe are removed. The expected value is the policy's intent, so a `MISMATCH` is a finding for the policy. The script writes `report.tsv` and `report.md` below `~/Research/.scratch/agentbox-probes/` and exits 1 on a `MISMATCH` or a `timeout`. `harness test` runs its cases with stubs of every program, so no case starts a sandbox, a frontend, an app or a launchd job.

- **The sandbox allows writes to `~/.cache/pocl`.** PoCL, the OpenCL runtime of the
  KernelAbstractions CPU backend from 0.10 on, writes each compiled kernel to that cache. A
  sandboxed run of a kernel that the cache does not hold failed with `CLError(1)`, so a `JLArray`
  test in a session failed where the same test passed outside it.

- **The test set "a side past its time gives no verdict" of `scripts/dispatch-delta-test.jl` names
  its fixture after the test process, and removes the fixture's compiled cache at the end.** The
  fixed name `DDSlow` gave every run the same UUID, so two runs at the same time shared one
  precompile lock file, and the precompilations that the set kills left temporary `jl_*` files in
  the depot's `compiled/` directory of that name. The fixture is now `DDSlow<pid>`, and its
  directory below `compiled/` goes with the run directories at the end of the file.

- **`scripts/dispatch-delta.jl` compares the method tables of a base and a head, loaded side by
  side, and the gate and `julia-branch-verifier` run it.** It loads both trees in two fresh
  processes through `TestEnv`, writes one JSON record per own method for each side, and fails on a
  new own-own or own-external ambiguity and on a new piracy in the package's module tree; added
  methods, new JET reports, findings that went away and dependency drift are information.
  `gate.jl` runs it as the step `dispatch` before `format`, and the verifier runs it for point 3 on
  every branch, in place of Aqua `test_piracies` in a session and the sibling-package exemption.
  The rule `julia-code` names it for the ambiguities that a branch adds. `Project.toml` adds Aqua,
  pinned to 0.8.18 because the piracy hunt is internal API, and JET 0.13.

- **`harness setup` installs srt 0.0.81 from a lockfile with any frontend.** The sandbox runtime ships no lockfile, so a pin of srt alone left its four dependencies open, and `node-forge` 1.4.0 has eleven advisories. Harness now carries `sandbox/srt/package.json`, which pins `@anthropic-ai/sandbox-runtime` at 0.0.81 and overrides `node-forge` to 1.4.1, and its `package-lock.json`, with the sha512 of each of the five packages. The new step copies both into a scratch directory, runs `npm ci --ignore-scripts --no-audit --no-fund` there, moves the tree to `~/.local/share/research-harness/srt/0.0.81/` and links `~/.local/bin/srt` to its `node_modules/.bin/srt`, the same on macOS and Linux. It refuses a Node.js below 22.12, the `engines.node` of srt, and an npm that is missing or fails leaves an installed version and its link as they were; the failure line names npm's cause, such as `code ENOTFOUND` and its `network request …` line. The Node.js minimum of `harness setup` and `harness doctor` rises from 20.16 or 22.3 to 22.12, so that setup upgrades an older Node.js before the srt step. Run `harness setup` to install it; `agentbox` starts a frontend under it.

- **`agentbox <frontend> [args…]` starts `claude`, `opencode`, `omp` or `agy` under the sandbox runtime `srt`, and `harness install` copies it to `~/.local/bin/agentbox`.** The new POSIX `sh` script `sandbox/agentbox` runs `~/.local/bin/srt --settings ~/.config/research-harness/sandbox/<frontend>.json -- <program> …` with the frontend's own settings file (`antigravity.json` for `agy`), the program from the `PATH`, and the caller's arguments unchanged. Claude Code gets `--settings ~/.config/research-harness/sandbox/claude-inner-off.json`, which `harness install` writes when `claude` is chosen and which turns its own sandbox off, since it fails inside `srt`'s; OpenCode gets `--standalone`, so its server runs inside the sandbox; oh-my-pi gets `--approval-mode yolo`. The frontend sees `AGENTBOX=1`. `agentbox` exits 2 with one line, and starts nothing, for an unknown frontend, a run inside `agentbox`, a missing `srt` (run `harness setup`), a missing settings file (run `harness install --apply`), a program not on the `PATH`, and a `--settings` of the caller's for `claude`. The launcher has mode 755, and a different mode of the installed copy is a change.

- **`skills/build-part/edges.md` names two more edge classes from two arbitrator rulings.** A path
  check written per segment whose exemption for one form, added in a fix round, let a path with a
  final `/` through; and a check that a symbolic link stays inside a tree, made on the normalised
  path, which keeps the directory name that the move renames. Both show that a fix round that adds
  a check can regress an edge of that check itself. `plan-parts` writes a part's *Decided at the
  edges* from this list, so the next part of each kind decides these before its build.

- **Web requests carry no identity of the user, and the guard refuses one that does.**
  `literature-scout` gains a section that sends every request anonymously: no name, email
  address, institution, `mailto=` parameter, API key or token, not even a placeholder address, and
  no new account or key; a rate limit or a page that asks for contact details makes that index a
  failed source. `instructions/core.md` states the same rule for every agent that loads it,
  because the scout loads none. No instruction said this before: the user saw scouts use the
  user's name and email address, and an OpenAlex search page asked an agent to create an API key
  with the user's email. The new web check, `hooks/guard/web_identity.py`, refuses a web fetch or
  a web search that carries the user's email address (`git config --get user.email`, also
  percent-encoded) or a `mailto=`, `email=`, `api_key=` or `access_token=` query parameter, and a
  shell command that carries such a parameter, or a URL and the user's email address. It covers
  the web tools of all four frontends, and oh-my-pi's `read` of a URL. The settings template runs
  the guard on `WebFetch|WebSearch`, which `harness install --apply` installs. The probe gives
  every hook a fixture git configuration with a known address, and 27 new corpus records cover the
  check. The fixture of the scout's render follows the source.

- **The probe `appleevent` of `sandbox/probe-daemon.jl` sends a real Apple Event, and K142 leaves `KNOWN_ISSUES.md` as a false result.** The probe ran `osascript -e 'tell app "Finder" to get name'`, which AppleScript answers from the script itself without an event, so it gave `:allowed` under any profile. It now asks the Finder for `name of startup disk`, which only an event answers. On macOS 27.2, under the rendered Kaimon profile and outside every agent sandbox, that event fails with `-54`, and an `AESendMessage` call that does not go through `osascript` fails with `-600`; the profile's `(deny appleevent-send)` and its deny of two Mach services each stop the event alone, before the Automation consent of macOS. So the Kaimon job cannot send an Apple Event to another app: `OPEN_GAPS` is empty, the header of the probe file expects `:ProcessFailedException` of `appleevent`, the cases of `harness test jobsandbox` pin both and the new default command, and `sandbox/daemon.toml` and the docs say that the profile stops an Apple Event.

- **The probe file `sandbox/probe-daemon.jl` has a constant `OPEN_GAPS`.** It names the negative probes that the Kaimon profile does not stop, which report `:allowed` under the profile, and the cases of `harness test jobsandbox` pin its value and check that the file's header comment expects no exception class of an open gap.

- **`julia-branch-verifier` reads the piracy baseline from the package's own Aqua call.** It said
  that most repositories name no Aqua in a `Project.toml`, so that a piracy check had no baseline.
  Every package of the tree it serves names Aqua in its `test/Project.toml`, and the tests of all
  but one run the piracy check. The verifier now says so: a package whose tests run the check has a
  base that passes it, and only a package with no Aqua, or with the check turned off, has no
  baseline.

- **The plan-parts spec format states the scope of a premise.** A premise asserts what the part's own §1 requirement needs and says nothing about another part's known-issue IDs: such a premise goes red when a sibling part merges, for a reason unrelated to the part whose loop it stops.

- **Kaimon keeps its Julia sessions under its Seatbelt profile.** Kaimon checks that a session's process lives with `ps -o state= -p PID`, and the exec of the setuid `/bin/ps` fails under a Seatbelt profile, so the server deleted the metadata of every live session and `start_session` timed out. `harness setup` and the dotfiles kit now install `sandbox/shims/ps`, mode 755, into `~/.config/research-harness/sandbox/shims/`, which Kaimon's plist puts first on the job's `PATH` and Kaimon's profile reads and does not write. The shim prints `S` where `kill -0 PID` succeeds and exits 1 otherwise, exits 1 with no output for Kaimon's `-o rss=,%cpu= -p PID`, and exits 2 for any other form; it counts a zombie as alive and a process that `kill -0` may not signal as gone. Run `harness setup` with the component `jobs` to install the shim, render the profiles again and reload both jobs.

- **Kaimon starts Julia sessions under its Seatbelt profile.** Kaimon starts every session on a pseudo-terminal with `forkpty`, and the profile denied the writes to `/dev/ptmx` and `/dev/ttysNNN`, so `start_session` failed with "Spawn failed: forkpty failed: Operation not permitted". A new required key of each job in `sandbox/daemon.toml`, `pty`, is `true` for Kaimon and `false` for `julia-update`; with `true`, the profile allows the operation `pseudo-tty` and reads, writes and ioctls of `/dev/ptmx` and of every `/dev/ttysNNN`, before the write denies. Seatbelt cannot tell the job's own pseudo-terminal from another terminal of the same user, so a process under Kaimon's profile can write into any terminal window of the user; `docs/src/security.md` states what this leaves open. `harness test jobsandbox` also opens a pseudo-terminal and forks a shell on one under Kaimon's profile. Run `harness setup` with the component `jobs` to render the profiles again and reload both jobs.

- **`skills/build-part/edges.md` names two more edge classes of a tool that reads files.** An
  input record with an empty list, which a check written with `all()` passes; and two inputs joined
  by a key and checked in one direction only, so an entry of the other input drops out without a
  message.

- **The CI test step runs with `check_bounds: auto`, not the `julia-runtest` default of `yes`.**
  A bounds check defeats `@inbounds`, so the local `MMatrix` and `MVector` of a static kernel
  escape to the heap, and a kernel that a compiled backend runs cannot allocate: under `yes`, every
  such testset throws `KernelException` on a host backend that compiles kernels, which is
  `KernelAbstractions` 0.10's `CPU()`. `pre-push` and the pre-commit probes already run with
  `auto`. The cost: no CI run checks bounds inside `@inbounds` code, and the allocation assertions
  that a `Base.JLOptions().check_bounds != 1` guard skips under `yes` run in CI on every platform.
  A run that still forces `yes` — `Pkg.test()` and `run-tests.jl` on Julia 1.12 and earlier —
  needs that guard on a kernel testset too.

- **The Kaimon server starts under its Seatbelt profile again.** The juliaup launcher, which starts the server and every Julia of its sessions, opens `~/.julia/juliaup/.juliaup-lock` for writing at every start, and the profile denied every write below `~/.julia/juliaup`, so the launcher exited with "Could not create lockfile: Operation not permitted" and launchd restarted the server without end. A new key of `sandbox/daemon.toml`, `allow_write_files`, names single files that a job writes inside a write deny; the profile allows them after the write denies. Kaimon's only such file is the lock file, so `juliaup.json` and the installed Julia versions stay unwritable, and the profile of `julia-update` does not change. `harness test jobsandbox` also starts the launcher under Kaimon's profile when `~/.juliaup/bin/julia` exists. Run `harness setup` with the component `jobs` to render the profiles again and reload both jobs.

- **No required CI job fetches the uv release from GitHub.** The `empty-home` job installs uv
  with `setup-uv`, which fetches it from the Astral mirror, and the `dotfiles` job makes the
  harness's environment once with it; `script-check.py` passes that environment to the services
  scripts as `$RESEARCH_HARNESS_PYTHON`, so `harness render` in a scratch home starts no uv. A
  slow GitHub release host timed out both jobs, and on macOS the services test failed at once
  with no uv on its `PATH`.

- **The build-part edges carry a class for a trace basis whose boundary condition silently shrinks the space its coupling's corner rule assumes.** A network ansatz built its basis with `Dirichlet()` while the coupling drops the first and last space function as corner functions, a rule written for `Free()`; the multipliers spanned 4 of 6 dimensions at one setting and none at another, and no test noticed.

- **The guard refuses `EnterWorktree` with a `path` inside `~/Research` outside a repository's
  `.claude/worktrees/`, and names `cd <path>` as a Bash call of its own.** Claude Code 2.1.319 asks
  the person for every such call ("permission-root relocation … a model-supplied worktree outside
  .claude/worktrees/"), as a safety check with `classifierApprovable: false`. After a hook's
  `allow`, Claude Code still runs the tool's own permission check, and that check's ask goes to the
  prompt, so neither a hook, an allow rule nor auto mode removes it. The worktrees here come from
  the `WorktreeCreate` hook into `~/Research/.worktrees/`, so every switch into one by path
  prompted. A `cd` into a worktree inside the working directory `~/Research` needs no prompt. The
  global worktree section says the same; a path in `.claude/worktrees/` passes, and a path outside
  `~/Research` still asks.

- **The Seatbelt profiles of the Kaimon server and the `julia-update` job let a process start.** Both profiles denied a read of the root directory `/` itself, which dyld reads when a process starts, so every process under them aborted at start-up and launchd restarted the Kaimon server without end. `sandbox/daemon.toml` now lists `/` as a read file of both jobs, a single path and not the tree below it, and `harness test jobsandbox` starts `/bin/sh -c true` under each rendered profile, or prints a skip line where `sandbox-exec` cannot apply a profile. Run `harness setup` with the component `jobs` to render the profiles again and reload both jobs.

- **`latex-verifier` runs Julia checks in Kaimon, and `math-verify` says where a check runs.** The
  agent gains Kaimon's `ex`, `check_eval`, `ping`, `start_session`, `manage_repl`,
  `search_methods` and `type_info`, so it iterates in a warm session instead of a new process for
  each probe. A new section of `math-verify`, which the agent loads, holds the rules: iterate in
  Kaimon, take every exit status and check count from `julia --startup-file=no`, run a script
  that loads `PythonCall` or `SymPyPythonCall` only in a fresh process, and reuse one Kaimon
  session per tree.

- **A transient download failure is tried again, in `bin/harness` and in CI.** The bootstrap's
  download of the pinned uv release made one attempt, and each `curl` of a release archive in the
  workflows too, so one HTTP 504 from the release host failed the job: on one pull request, eight
  jobs of two runs failed this way, twice. `bin/harness` waits 5, 15 and 45 s and tries again
  after an HTTP 408, 429 or 5xx, or a network error, with one line on stderr per wait; a 404, a
  bad URL or a local write error still refuses at once. Each `curl` takes `--retry 6`. New cases
  of `environment` serve 504 twice, then the archive; 504 always; and 404 and a refused redirect,
  each asked once.

- **`julia-load-doctor`'s class table states each class in the present tense.** The rows "moved
  to an extension" and "needs a rewrite" used "used to", "now" and "no longer", which the rules
  for instruction files ban. The meaning of both rows is unchanged.

- **`build-part` gives each critic the base.** A round-1 critic got six inputs, and the base was
  not among them, but `part-critic` requires it and stops without it. The skill passes seven, so a
  critic of a part of another pair judges the right range at its first spawn.
- **`skills/build-part/edges.md` names two more edge classes that the loops found late.** An exit
  status read from a Julia `Process` as `exitcode` alone, which is 0 for a child that a signal
  ends; and a mutant reproducer that never runs the tests on the unmutated tree, so a test file
  that fails there for another reason reads as every mutant killed.

- **The build-part edges carry a class for a generated page that grows past Documenter's `size_threshold` while every test stays green.** One `@autodocs` on `library.md` renders every docstring the package holds, so a part that adds a page of them failed the Documentation job alone — invisible for three critic rounds, because that job is not a required check.

- **The harness runs on Ubuntu 24.04, whose `python3` is 3.12 and whose Node.js is 18.** `bin/harness` starts on Python 3.9 or later: below 3.14 it goes on to `uv sync` with `UV_PYTHON=3.14`, so uv downloads Python 3.14 for the Python environment, and it runs no command on the older interpreter; it exits 2 below 3.9, and in a session with no environment, where it says to run `harness` once in a plain terminal. With `UV_PYTHON_DOWNLOADS=never` and a sync that fails, a second line names `uv python install 3.14`. `harness doctor` reports a `python3` below 3.14 as a `WARN` when the environment's interpreter is 3.14 or later. Where the apt candidate of `nodejs` is below the minimum, `harness setup` installs the Node.js 24.22.2 release of nodejs.org that `setup/tools.toml` pins, after a check of its sha256: it unpacks the whole tree into `~/.local/share/research-harness/node/<version>/` with tarfile's `data` filter and links `node`, `npm` and `npx` into `~/.local/bin`. It installs nothing from an archive with an absolute member, a member that the filter refuses or a link that leaves the tree, and nothing where `~/.local/bin` holds a directory of one of the three names.

- **`harness install` writes the `srt` settings of each chosen CLI frontend.** The new `sandbox/policy.toml` holds what the sandbox runtime `srt` adds to the `sandbox` section of the Claude Code settings template: the read limit's `allow` list, and per frontend its own state paths, its extra write denies and the template's denies that it needs itself. `lib/harness/sandbox.py` renders one file per frontend that `[setup]` chooses, `~/.config/research-harness/sandbox/<frontend>.json`, from both: the template's lists with each `~` expanded, no write to another frontend's state, the home directory denied for reads except the policy's paths, the credential files as read denies, and the real path of `$TMPDIR` writable. The install writes `~/.claude/settings.json` as before.

- **On macOS, the Kaimon server and the `julia-update` job run under a Seatbelt profile.** Code that a session runs through Kaimon's `ex` can no longer read the home directory outside `~/Research`, the Julia depot, juliaup, Kaimon's own directories and git's configuration, and cannot write the depot's `bin/` and `config/`, juliaup's state, the harness's `githooks/`, or `.git/hooks`, `.git/config` and `.githooks` below `~/Research`; opening an app through Launch Services and a mount are denied. The profile also denies `appleevent-send` and two Mach services of Launch Services, and each of the two denies alone stops an Apple Event to another app. The network and the Mach services, which Metal needs, stay open. The rules of both jobs are in `sandbox/daemon.toml`; `harness render sandbox/<job>.sb` prints a job's profile with the profile's home and the per-user directories of `getconf`, and `harness setup` and the dotfiles kit write it into `~/.config/research-harness/sandbox/` before they load the job, whose plist starts it with `/usr/bin/sandbox-exec -f`. Run `harness setup` with the component `jobs` to install the profiles and load both jobs again; `sandbox/probe-daemon.jl` holds the probes that show the profile at work through `ex`.

- **`julia-load-doctor` has two more cause classes: missing manifest and stale manifest.** In a
  replay of two real load failures, the agent found both causes but no class fitted either: one
  report answered "nearest is upstream regression", the other "none of the four". One report also
  called the gitignored `Manifest.toml` tracked, which invites a commit of the re-resolved file.
  The agent states that `Manifest.toml` is gitignored, checks it with `git check-ignore`, and
  names why a worktree has no manifest: the worktree hook copies the main checkout's manifest only
  when it fits `[compat]`. The description adds "is required but does not seem to be installed"
  as a trigger, and the agents page lists six classes.

- **The guard reads a write that a quote, an ANSI-C quote or a shell script hides.** The keyword
  pre-filters of the shell checks read the command without its quotes and backslashes and as the
  shell splits it, so `r""m -rf`, `git arch""ive -o`, `g""h api -X DELETE`, `git a""dd -A` and
  `t''ee` reach their checks; before, each passed. The two checks that model Claude Code's own
  text match for the sandbox keep their raw-text filter. The shell reader decodes an ANSI-C quote
  `$'…'` and a locale quote `$"…"` in three readings, and each check answers the strongest: bash's
  (an unknown escape keeps its backslash, a NUL ends the quote), zsh's (an unknown escape drops
  its backslash, a NUL ends the word, `\C` and `\M` flag the next character), and one that decodes
  neither, as before. So `git push --force-$'w'ith-lease origin main`, `--force-$'\w'ith-lease`,
  `$'rm\0' -rf …` and `r$'\C'm -rf …` are refused. Inside double quotes a backslash-newline is
  removed, as the shell removes it, so `"r\<newline>m" -rf …` is refused; before, it passed. A
  lease push with an option that the shell expands into a lease (`--force-$w`, `--$(…)`) is read
  as one: refused when it names a default branch, asked otherwise. The scripts of `sh -c`,
  `bash -c`, `zsh -c` (and `dash`, `ksh`, `mksh`, `ash`, `csh`, `tcsh`, and `fish` with `-c` or
  `--command`) and `eval` are read as parts of the command, three levels deep, by the checks of
  `rm`, `git archive`, `gh api`, `gh pr create`, the `gh` watchers, `git add` and the three `git`
  writes, and by the Bash rules and the path check of Antigravity; a `git` write inside such a
  script is never allowed with no prompt. A script with an open quote is read with the quote
  closed, since sh, bash and dash run the lines before it. The `git` write check allows only a
  command of plain text (no `$`, backslash, backtick, `#` or `!` outside a single quote), so no
  reading that one shell does not run can allow a write. K88 shrinks to a program that a variable
  or a substitution names, and K92 to a path that a substitution makes; K138 records the same
  limit of the other checks, K140 a command that only dash runs.
- **A lease push reads the default branch of the repository that it pushes from.** The test for a
  default branch reads `origin/HEAD` in the directory after each `cd` before the push and each
  `-C` or `--git-dir` of its `git`, as well as in the call's working directory, so
  `git -C ../Other push --force-with-lease origin trunk` is refused when `trunk` is `Other`'s
  default branch; before, it asked. The value of an option, such as `-o main`, no longer reads as
  a target: `git push --force-with-lease -o main origin feature` asks instead of being refused.

- **`ci-triage` takes the known failures from each repository's `KNOWN_ISSUES.md`, and the gating
  checks from the ruleset that protects `main`.** It read its expected-red set from one task file
  of the tree, which had moved and closed with the set empty, so a graded run across 37
  repositories reported a `Documentation` failure that the repository's `KNOWN_ISSUES.md` records
  as a real regression. It also counted `Documentation` as gating, which no ruleset requires. The
  ruleset is read through `rules/branches/main`, because the classic protection endpoint answers
  404 where only a ruleset protects the branch. A third trap is added: pass a batched GraphQL query
  as a file, `gh api graphql -F query=@<file>`, because the same query given inline failed on the
  sandbox in that run. The agent gains the `write` tool for that file, limited by its text to one
  scratch directory.

- **`git-hook-triage` is retired, as superseded.** In about ten weeks of transcripts, hooks blocked
  297 commits and 73 pushes, and no session or sub-agent called the agent. The hook output names
  the failed stage and its fix, so a session reads it in one step and a hand-off costs more. The
  silence of a push to `main` and the `git ls-remote` check are in the tree instructions, which
  every session loads, and a failed load test goes to `julia-load-doctor`. `ci-triage`,
  `julia-load-doctor` and the agents page no longer point to it. `harness install` reports each
  installed copy as `EXTRA` and leaves it; remove those by hand.

- **A `gh` watcher polls at most every 30 seconds.** The new guard check `gh_watch_interval.py`
  refuses a `gh run watch`, and a `gh pr checks --watch`, whose `-i` or `--interval` is missing
  or below 30 seconds, in every frontend, with the reason to add `--interval 60`. At `gh`'s
  default refresh of 3 seconds (`gh run watch`) and 10 seconds (`gh pr checks --watch`), two
  watchers on half-hour docs runs tripped GitHub's secondary rate limit; the REST Actions
  endpoints then answered 403 for every session of the account for more than 15 minutes, while
  `gh api rate_limit` still showed most of the core quota left. Every waiting command in
  `CLAUDE.md`, `julia-pr-shepherd`, `/review-pr`, `/merge-pr`, `build-part` and `build-reviewed`
  carries `--interval 60`, and `CLAUDE.md` and `ci-triage` say how to read a branch or a deploy
  with `git` while the limit holds.

- **The audit skill asks for concretely typed struct fields.** `julia-package-audit` told an
  auditor to prefer "abstract rather than concrete field annotations", the opposite of the rule it
  audits for: an abstract field makes every read of it infer as `Any`. It now says that every field
  is concretely typed, with a type parameter where the field would be `Any`, a bare `Matrix` or an
  abstract type. The same paragraph dropped its count of the repositories that run JET, which had
  gone stale. `rules/julia-code.md` and `julia-structure` route the question "which methods take
  this type" to Kaimon `search_methods` with the type as the query, which runs `methodswith(T)`;
  the rule names its blind spot, the methods of `T`'s supertypes.

- **`julia-test-runner` and `changelog-scribe` run on the `medium` tier, Sonnet, not on `small`,
  Haiku.** On Haiku the runner reported totals that its own rows did not sum to, among them 3102
  for a base whose rows sum to 2902, and each such report cost the dispatcher a check and sometimes
  a run on Opus. The scribe drafted an entry that named four files that do not exist. Both agents
  read and report, which needs no Opus, so `medium` is the tier between the two. `build-part` still
  forbids a `model` override when it spawns the runner. With no agent of `agents/` left on the
  small tier, the Antigravity selftest renders a scratch agent of that tier.

- **The Kaimon check refuses a session key that names no live session, and a key under a name
  that the tool does not take, on every Kaimon tool in all four frontends.** Most stale keys named
  a session that had died, and Kaimon drops `session` on `ex` and `ses` on the other tools without
  a word, so the call ran in whatever session Kaimon picked. The check reads the gate files in
  Kaimon's `sock/` directory at each call and keeps nothing; `manage_repl` keeps its `shutdown` of
  a gone session. The core instructions and *A warm session for probes* ask for one session per
  tree, reused, and send "disconnected", "No session matched" and a Kaimon that is not connected to
  a fresh process, as a start that timed out twice already was. Claude Code's guard matcher is now
  `mcp__kaimon__.*`.

- **`harness setup` closes the gaps that a clean Ubuntu install left to the user.** With the component `jobs`, the new optional profile key `claude_remote` names the `~/.claude` repository: a terminal run asks for it, the plan clones it into a missing or empty `~/.claude` as its first step, before any installer can write below `~/.claude`, and without it no autocommit job is rendered or enabled (the `claude-autocommit` script is still copied), so `harness doctor` reports the job `SKIP` instead of a `FAIL`. After the jobs start the Kaimon server, the token step waits up to 60 s for the server's key. The plan prints one `export PATH=…` line for the directories of the installed tools that the starting `PATH` lacks, and with zsh as the login shell asks y/N to append it to `~/.zshrc`; a `~/.zshrc` that holds the line already gets no second copy. On Ubuntu without an apt candidate, chezmoi installs from its pinned release 2.73.2. The Antigravity line by hand says to run `harness install --apply` after the app's first start, and `harness doctor` prints every line of an install warning, the further lines indented below its `WARN` line.

- **The builder-critic loop keeps a builder's scratch files in `~/Research/.scratch/builder/<worktree name>/`, copies `env.ts` in place, and answers every CodeRabbit comment before the merge.** The builders put mutant lists, suite logs, generated mutant lists and pull-request bodies below the worktree's `.claude/scratch/`, where the shell sandbox refuses every write: 9 failure lines in 6 parts of the second audit window. `evidence.md` no longer says that the Write tool of a worktree-isolated agent refuses `~/Research/.scratch/`; a probe wrote there with both the Write tool and the shell. The critic's copy in `evidence.md` and `copy_command` in `run-tests.jl` add `--inplace`: rsync wrote the temporary copy of `env.ts` as `.env.ts.XXXXXX`, a name the sandbox denies below a session's working directory, so the copy exited 23 and left a file no one could remove (4 lines in 4 parts). `build-part`, `build-reviewed` and `julia-pr-shepherd` read CodeRabbit's comments once its check has run, fix each defect on the branch, and reply `fixed in <sha7>` or `rejected: <reason>` in each thread; in the window, 17 defects that CodeRabbit found first on loop pull requests appear in no critic report.

- **A new guard check allows three `git` writes when nothing is lost, and asks otherwise.** A
  `git worktree remove --force` (or `-f`) of a worktree below `~/Research/.worktrees/` runs with
  no prompt when a remote-tracking ref contains its HEAD and no tracked file is modified or staged;
  otherwise the prompt names the commit or the files that would go. A `git cherry-pick` runs with
  no prompt in such a worktree or in a checkout whose `origin` is in an own organisation. A
  `git push --force-with-lease origin <branch>`, or with `HEAD:refs/heads/<branch>`, runs with no
  prompt to an own organisation when the lease names no ref or the pushed branch, `origin` has no
  `remote.origin.push` refspec, and in the `<branch>` form the branch is a local one. A lease push
  that names `main`, `master` or the branch of `origin/HEAD` as its target is refused, also inside
  a command of several parts; so is one that names no branch (`--all`, no refspec, `HEAD`, a glob
  or an expansion), and a plain `--force` stays refused.
  The settings template drops the `ask` rules on `git cherry-pick *` and on a forced
  `git worktree remove`, and the `deny` rule on `git push --force-with-lease *`, because a matching
  rule overrides a hook's `allow`. Any other form of these writes asks, in every frontend.

- **A main Claude Code session hands off at 400k tokens of context, and a Kaimon `ex` call waits
  up to 240 s before it becomes a job.** Each model call reads the whole context again: in the
  two weeks to 2026-11-01, desktop main sessions cost $1,744 of $4,932 input at a mean context of
  336k, and the 29 that reached 500k cost $1,152. The new hook `context-handoff.py` runs on
  `UserPromptSubmit` and `PostToolUse`, reads the size of the last model call from the transcript,
  and at 400k or more tells the session to finish the step, record its state and propose a new
  session; a tool call gets the line once per 100k. In the same window Antigravity agents called
  `check_eval` 11,840 times, 95 % of them as a model turn of their own at a median gap of 8 s,
  because a job id leaves an agent no way to wait. `kaimon.plist` and `kaimon.service` set
  `KAIMON_GATE_PROMOTE_AFTER=240`, which would have removed 61 % of those polls; oh-my-pi's
  request timeout for Kaimon rises from 120 s to 300 s to stay above it. `evidence.md` and
  `ANTIGRAVITY-DELTA.md` say to collect a job once, after other work, and to hand a longer run to
  the caller. Install with `harness install --apply`, then load the rendered Kaimon unit again.

- **Two lean agents write books and papers: `editor` and `writer`.** A session that writes a
  manuscript starts one `editor` per unit (a chapter, an appendix or a section) in the background.
  The editor fills the writer's brief, starts a `writer` in the foreground, verifies every page,
  proof and script itself, sends its findings to a new writer (at most three writers per unit),
  merges the shared files and commits. Both load no `CLAUDE.md` and read the `Papers/` and `Books/`
  instruction files instead. By the size of their text, each starts at about 15k tokens, the 10k of
  `worker` plus its body and the `math-verify` and `latex-revision` skills, against about 66k for
  `general-purpose`, which ran this work before. A fix round is a new writer because a `SendMessage`
  to a writer resumes it in the background: the editor's turn then ends, and with it the editor's
  run, before the commit. The editor keeps its cache for one hour, because it waits for each writer
  with the unit read into its context. Both agents port to OpenCode (editor to writer is the second
  level that `subagent_depth` 2 allows), oh-my-pi and Antigravity through the adapters.

- **The build-part edges carry a class for a test deleted on a defect's claim instead of on a mutant.** A critic called a load-bearing assertion a tautology, a brief passed the claim on, and the only check that caught the mutant of the field declaration was deleted while the real tautology stayed beside it. Run that mutant cold before a deletion is ordered.

- **`gh pr create` in an own organisation and `gh api graphql` with a query in a file no longer
  ask.** The new guard check `gh_pr_create.py` reads every `-R` and `--repo` of a `gh pr create`
  or its alias `gh pr new` in every frontend: it lets a call through when each names an own
  organisation, asks for any other repository, and refuses a call with none, with the reason to
  add `--repo <owner>/<repo>`.
  oh-my-pi's final `prompt` pattern `gh pr create*` is gone, so under oh-my-pi an own-organisation
  call runs also inside a pipe or after `&&`, where the pattern had asked, and a sub-agent, which
  has no prompt, had to hand the command to its caller. The settings template allows
  `gh pr create * -R <org>/*` and `* --repo <org>/*` in place of the two `ask` rules for a
  repository flag after the first argument. The `gh api` check reads the query of
  `-F query=@<file>` and of `--input <file>.json` and decides it as an inline query; it asked for
  each before, 25 prompts in four weeks for read-only queries and review-thread replies. A query
  that it cannot read still asks, and so does a query file whose name another part of the same
  command holds, which could write the file before `gh` reads it.

- **The harness drops iTerm2: the component `iterm`, the hook `cc-status` and the doctor check of
  iTerm2 are gone, and the Linux plan of `harness setup` prints the lingering line only where
  lingering is off.** The settings template no longer runs `cc-status`, so the events
  `Notification`, `SessionEnd`, `Stop`, `StopFailure`, `SubagentStop` and `UserPromptSubmit`, in
  which it was the only hook, run no hook. `harness setup` installs no Homebrew cask. A profile
  whose `[setup]` still names `iterm` is refused as any unknown component is: `harness setup`
  exits 2 and `harness doctor` prints a `FAIL` line of `profile`; remove `"iterm"` from
  `components`. `harness install` lists an installed `~/.claude/hooks/cc-status` as `EXTRA` with
  its `rm` line, and `--apply` does not remove it. With the jobs on Linux, `harness setup` reads
  `loginctl show-user <user> -p Linger` and leaves out `sudo loginctl enable-linger "$USER"`
  under *By hand* when it reads `Linger=yes`; a `loginctl` that is missing, fails or prints no
  `Linger=` line keeps the line, and so does a uid with no user name.

- **The build-part edges carry a class for a gate check that reads presence and a count but not the relation its clause names.** A spec check found a `@safetestset` line and counted the file's lines, while the clause said the line is in the `slow` group and the head had it in `core`, so the gate passed on a head that broke its own clause.

- **`harness setup` explains each question, and reads a list answer as you mean it.** Before
  each question for a required key of a new profile, `setup` prints what the key holds and
  whether its answer is the same on every machine that shares the tree; the lists of frontends
  and components give one description per name, and the `develop` question says that it is for
  a machine that changes the harness's own code. A list answer is either items separated by
  commas or a TOML list such as `["a", "b"]`, and the prompt says that it replaces the example's
  list. An item that holds a bracket or a quote, a TOML list that does not parse, holds a value
  that is not a string or holds an empty string, an answer with no item, and an `org` item that
  is no GitHub account name are refused with one line, and the question comes again; before,
  such an answer went into the profile as it was, brackets and quotes included. The profile now
  refuses an `org` entry that is no GitHub account name (letters, digits and single hyphens, 1
  to 39 characters, not starting or ending with a hyphen) with exit 2, naming the entry: correct
  such an entry in an existing profile. `docs/src/profile.md` gives the table of the questions,
  and the setup pages link it.

- **`harness repos pull` fast-forwards past a local change that already equals the incoming
  content.** After `harness githooks --apply` wrote the same hooks and workflow that a merged pull
  request brought, every checkout was skipped with "the incoming commits change local changes",
  and the user had to restore each file by hand. Such a file is now no clash: `pull` resets it to
  `HEAD` and fast-forwards, which writes the same content back, and the line names the files it
  dropped. A local change that differs from the upstream still skips the repository.

- **The Julia packages' hooks fix the findings of the review of their combined rollout.** After
  an interrupt, `pre-push` waits at most 10 s after the SIGKILL of the suite's group; a group
  that still has a process then ends the hook with exit status 130 and one line that names the
  group ID and says that processes of the suite are left, so a process that SIGKILL cannot end no
  longer holds the push for ever. A further interrupt, from the first one to the exit, does not
  end the hook early: the hook holds it, with SIGINT deferred. The time box of `pre-commit`
  measures its grace after the SIGTERM on the monotonic clock, so a step of the wall clock cannot
  end it early. For a `Project.toml` with a `name` and no `uuid`, `pre-commit` prints one line
  that no load test runs, and why. A file that does not parse is refused with the parser's reason
  after its location, also for an error that spans more than one character. K134 now also covers
  a project with a `name` and no `uuid`, and K135 the SIGKILL timers and the group check on a
  group ID after the suite is reaped.

- **The `gh api` check passes a Git Data write in an own organisation.** A POST to
  `repos/<owner>/<repo>/git/blobs`, `git/trees`, `git/commits` or `git/refs` passes when `<owner>`
  is in the `org` list of the profile, compared without case, so a branch made through the Git Data
  API no longer asks once per call. A PATCH of a ref, any DELETE, a call with `--hostname`, and a
  write elsewhere still ask or are refused as before; a profile that is missing or has no `org`
  list of strings makes every such write ask.

- **`harness ci-protection` also protects the Harness itself, with the jobs of its `test.yml` as
  required checks.** After the packages and experiments, it plans and, with `--apply`, writes the
  ruleset `main` of the Harness checkout that runs it, in the packages' form, and `--remove-classic`
  treats it the same way. The Harness requires its own list, `HARNESS_CHECKS`: the jobs of
  `.github/workflows/test.yml` that report on every pull request and are not warnings, so not
  `Python 3.x`, and nothing of `julia.yml` or `docs.yml`, whose path filters would leave a pull
  request pending. `ruleset_problem` judges a ruleset against the list of its repository. A case
  reads `test.yml` with PyYAML and fails when `HARNESS_CHECKS` differs from it, so a renamed or an
  added job fails `harness test` rather than leave every pull request pending.

- **The `downgrade` job of `CI.yml` resolves `Project.toml` and `test/Project.toml` together
  (`projects: ., test`), and checks the lower bounds of both.** A resolve of the root alone took
  each indirect dependency at its newest version, and the test run, which keeps that manifest, then
  could not add a test-only dependency that caps it: DocStringExtensions 0.10.2 against Documenter
  1.19, and CEnum 1.0.0 against CairoMakie and Metal. Such a package failed the job whatever its
  floors. With both projects in one resolve, a package with Documenter and CairoMakie in its tests
  passed the floor check and its suite on Julia 1.12.7, once two test floors that could not be
  reached were raised. The floors in `test/Project.toml` are now tested too, so a false one turns
  the advisory job red.

- **The Julia packages' hooks fix the findings of the second review of their rollout.** After an
  interrupt, `pre-push` waits until no process of the suite's group is left, and kills a process
  that still runs at the grace time also after the suite itself has ended; it starts the suite
  with the interrupt deferred, so no interrupt finds the suite started and not yet watched. The
  time box of `pre-commit` closes its SIGKILL timer before it returns. Both programs count a
  `Project.toml` as a package only with a `name` and a `uuid`, and refuse a name that is not an
  identifier, or that the parser reads as something else, such as the keyword `end`, before they
  build code from it, so a name can no longer run code of its own.
  The lint stage passes the staged paths after `--`, and reports a `fatou` exit with no finding
  line as a failure of `fatou` with its exit status, not as a count of findings. A failed load
  report starts at its `ERROR:` line. The refusals for a `Project.toml` or a `.jl` file that does
  not parse also print the error's location. K131 to K135 record what the review found and this
  change does not fix: no cap on the output that the time box captures, no bound for a process
  in uninterruptible I/O, a suite that tests the working tree and not the pushed commit, a
  fallback suite that ignores `test/Project.toml`, and a time-out at the moment the program ends
  that can still signal its freed group ID.

- **The Julia packages' hooks no longer hang past their time limits, and check what the rollout
  review found unchecked.** The lint stage and the load test of `pre-commit` run in a process
  group of their own: at the time limit the hook kills the group and returns without waiting for
  the output, so a `fatou` launcher whose child holds the output no longer holds the commit
  (K108, K129). The load test has a limit of 600 s, and also runs for a commit that only deletes a
  `.jl` file. One file that does not parse no longer lists every staged file as not formatted. A
  staged `.jl` symlink to a missing file or to a directory is refused with one line instead of a
  stack trace. Both programs read the package name with `TOML.parsefile`, so an indented or
  single-quoted `name` counts, and a `Project.toml` that does not parse is refused. Both
  launchers decide without `julia` whether a check must run, so a `julia` that cannot start no
  longer blocks a commit with no `.jl` file or a push of a topic branch. `pre-push` kills a suite
  that still runs 30 s after an interrupt, keeps waiting through a second interrupt, and names
  both `main` and `master` when it refuses a push. K130 records that the formatting stage has no
  time limit.

- **A `fatou` that cannot start no longer blocks a commit in the Julia packages.** When `fatou` is
  on the `PATH` but the system cannot start it, such as a script whose interpreter is missing, the
  lint stage threw an uncaught error: the commit was refused, and the NFC and load stages never
  ran. The stage now prints `fatou lint: could not start — stage skipped, not a failure` with the
  error, and the commit goes on to the later stages, as a missing `fatou` does.

- **`skills/build-part/edges.md` names two more edge classes from a part's first critic round.**
  A written output series whose test checks only its length or type, so a mutant that writes zeros
  or another series survives; and a constant factor of a formula that the one test fixture sets to
  1, so dropping the factor survives. `plan-parts` writes a part's *Decided at the edges* from this
  list, so the next part of each kind decides these before its build.

- **The Julia packages' pre-commit hook needs JuliaFormatter 2.14 or later, and checks a `.jl`
  file that becomes a symlink.** The formatting stage passes `throw_on_error = true`, which
  JuliaFormatter has from 2.14 on; an older release, such as 1.0.62 or 2.4.0 from a coauthor's own
  environment, made every staged file read as unformatted. The stage now refuses such a release
  with one line that names its version and the minimum. JuliaFormatter 2.14 supports Julia 1.10
  and later, so every package's Julia floor of 1.12 can use it, and the harness's Julia
  environment pins `JuliaFormatter = "2.14"`. The staged-file filter of the launcher and of
  `pre-commit.jl` includes a type change (`T`), so a `.jl` file replaced by a symlink no longer
  skips the stages.

- **The Julia packages' hooks need Julia only where they run a check, and check renamed, non-ASCII
  and unparsable files.** Without `julia` on the `PATH`, `pre-commit` passes a commit with no
  staged `.jl` file and no change below `test/`, and `pre-push` passes a push that updates no
  `main` or `master`, as the shell hooks before `pre-commit.jl` did; every other commit or push is
  still refused. `pre-commit.jl` lists the staged files with `-z`, so a path with non-ASCII
  characters reaches the stages as itself and not in git's quoted form; it includes renamed files
  (`--diff-filter=ACMR`), which skipped every stage before; and it formats with
  `throw_on_error = true`, so a file that does not parse fails the formatting stage, where
  JuliaFormatter 2.14 reported it formatted. K128 records that every stage reads the working
  tree, not the index.

- **`harness setup` no longer stops at `harness trust --apply` on a new machine (K126).** The step
  runs only with the frontend `claude`, and only once Claude Code has written `~/.claude.json` at
  its first start; before that, the run prints the step by hand ("start claude once, then run
  harness trust --apply") and goes on to the jobs, the Kaimon token and `harness doctor`. A machine
  whose `[setup]` does not choose `claude` has no trust step. The harness still writes no
  `~/.claude.json` that Claude Code has not made, and the setup pages drop the `echo {}` way past
  the stop.

- **`skills/build-part/edges.md` names two more edge classes from a reviewed part's loop.** A
  clause met through a term outside the quantity the clause names, where the script asserted on
  its own training loss and only an extra term fell; and a named mutant whose test the correct code
  fails as well, so the test cannot tell the two apart. `plan-parts` writes a part's *Decided at
  the edges* from this list, so the next part of each kind decides these before its build.

- **Every JSON read goes through `jsonio`, every merge into a file another program owns through
  `ownedjson`, every secret write through `write_private`, and every `subprocess.run` names a
  timeout.** A key twice in one object, a `NaN` or a deep nesting is now refused at each read
  with a message that names the text and the line, where `json` kept the last value, read the
  constant or raised `RecursionError`; ruff bans `json.load` and `json.loads` outside the two
  copies of `jsonio` and the dotfiles kit's tests.
  `jsonio.loads` takes `top=` for a top level that is an array, a string or any value. The merges
  of Claude Code's `settings.json`, `~/.claude.json` (`harness trust`), and Antigravity's CLI
  settings, `config.json` and `mcp_config.json` keep every byte that they do not change: a
  minified `config.json` stays minified and is no longer replaced at each install (K102), a key
  twice in `config.json` exits 2 before anything is written (K101), a number that `json` writes in
  other text no longer stops the merge, a key twice inside the Kaimon entry of `mcp_config.json`
  now exits 2, and `harness trust` writes a symlinked `~/.claude.json` through to its target. A
  file with a mode, and a backup, are written with their mode from the first byte (K94), and the
  install refuses such a target whose directory it cannot write. Each `subprocess.run` names
  60 s for a local program, 300 s for one that reaches the network, or `# no timeout: <reason>` for
  a long run; `harness` turns a program past its timeout into one line and exit 2, the bootstrap's
  `uv sync` into a refusal, and `harness test --changed` no longer waits on a `git diff` that does
  not end (K110). `lib/harness/strict.py` holds the timeouts and refuses a `chmod` to a private
  mode after a file write outside `fsutil.py`.

- **The setup pages run `harness setup`, and a new setup reference gives each of its steps by
  hand.** `setup-macos.md` and `setup-linux.md` shrink to the prerequisites, the clone,
  `harness setup` with its questions, `--dry-run` and `--yes`, and the check with
  `harness doctor`. The new `setup-reference.md` holds each step of the plan in its order, from
  the profile to `harness doctor`: what `harness setup` does there, why, and the commands for
  macOS and Ubuntu, with every command of the old pages; and the steps that `harness setup` does
  not do: checking the machine, the Antigravity app, lingering, the dotfiles and a machine reached
  over SSH. `dependencies.md` groups the tools into *You provide* (Python, uv and git, with the
  `brew` and `apt-get` lines) and *`harness setup` installs*, whose rows now include chezmoi and
  Antigravity; each row says which component or frontend needs it, and the page says that the
  install needs Julia only with the component `julia`. Each `FAIL` of `harness doctor` now names
  a section of `setup-reference.md`, or *The check that it worked* for `harness test`, and a case
  of `harness test doctor:minimum` holds every section that `FIX` names to a heading of its page.

- **K123 leaves `KNOWN_ISSUES.md`: Antigravity refuses a tool call whose `PreToolUse` handler
  passes its `timeout`.** In Antigravity 2.28.2, a handler with `"timeout": 2` that slept 5 s was
  killed, and `run_command` of `echo timeout-probe` failed with `JSON hook
  "jsonhook__harness-guards_PreToolUse_0_0" failed: command failed: signal: killed`; the command did
  not run, and no dialog appeared. So the guard's handler, which carries no `|| exit 2`, fails
  closed at its 15 s timeout as it does on a non-zero exit, and a slow guard costs time but lets no
  call through.

- **OpenCode's guard plugin and oh-my-pi's guard extension run the guard package, `hooks/guard/`,
  in place of their own path guards and the seven guard scripts.** Each plugin, now about 60 lines,
  sends each tool call to `<python> <its directory>/../hooks/guard --from opencode` or
  `--from omp`, with the interpreter that `harness install` writes under `python` into the
  `guard-paths.json` beside it, and applies the answer; a list without `python`, a guard that cannot
  start, exits non-zero, prints no valid answer or does not answer within 10 s refuses the call,
  and `python3` from the `PATH` is no longer run. The tables `frontends/opencode.py` and
  `frontends/omp.py` hold what the plugins checked: the path lists, OpenCode's list in
  `$OPENCODE_CONFIG_DIR`, its in-place edit refusal and its `rtk` form, oh-my-pi's own directory,
  hashline and patch headers and a sub-agent's write to `agent://`, which reads `Call.caller`
  (K120). The seven scripts (`no-blind-stage.py`, `no-shell-file-write.py`, `gh-api-writes.py`,
  `rm-scope.py`, `git-archive-output.py`, `sandbox-semantics.py`, `kaimon-session.py`) are
  removed, and `harness install` installs the package into both frontends; it deletes no file, so
  old copies of the scripts stay in their `hooks/` and nothing runs them. The decisions tighten in
  a few places, each a record of `tests/guard/corpus.jsonl` with its reason, and the forms of K14
  with a redirection, an assignment or `time` before a `cd` are refused. The Bash rules of the
  path list meet only the word lists that hold all their needed texts, so a crafted command of
  1 MiB costs 484 matcher calls where it cost 36,438,620.

- **`harness setup` sets up a machine in one run: the tools and frontends of `[setup]`, then
  `harness install --apply`, `core.hooksPath`, `harness trust --apply`, the jobs, the Kaimon
  token and `harness doctor`.** In a terminal it creates the profile from the example when there is
  none, asks for the frontends and components from numbered lists, writes `[setup]`, shows the
  plan and runs it after y/N; `--yes` reads `[setup]` and asks nothing, and `--dry-run` prints
  every command and changes nothing. macOS installs through Homebrew. Ubuntu installs each package
  whose apt candidate meets the minimum of `dependencies.md` in one `sudo apt-get install` line,
  and gitleaks, actionlint and RTK from the pinned releases of the new `setup/tools.toml`, each
  checked against its sha256. The vendor installers run unattended, the OpenCode one with
  `--no-modify-path` and only without `opencode` on the `PATH`, the juliaup one only without
  `juliaup`. A tool that is still below its minimum after its upgrade fails its step; for Julia,
  whose `juliaup update` keeps the default channel, the line names
  `juliaup add release && juliaup default release`. A failed step, a missing `sudo`, no terminal
  without `--yes`, a profile whose `[setup]` cannot be written in place, and an unknown system or
  architecture exit 2; a FAIL of the final `harness doctor` exits 1. The dotfiles kit's harness
  step now runs `harness setup --yes` in place of `harness install --apply`, and the kit's example
  machines use the Julia channel 1.13, the minimum of `dependencies.md`: a copy of the kit whose
  `julia_default` is below 1.13 must raise it, or `harness setup --yes` stops at Julia.

- **Antigravity runs the guard package, `hooks/guard/`, in place of its own guard hook.** Its
  `hooks.json` runs `<python> ~/.gemini/config/hooks/guard --from antigravity` on every tool call,
  and `harness install` copies the Claude Code layer's guard package to
  `~/.gemini/config/hooks/guard/`; it no longer installs `config/hooks/guard.py` or the seven guard
  scripts there, and deletes neither: `harness install` lists the old copies as extra files, and
  nothing runs them. A table `frontends/antigravity.py` maps each tool onto a neutral action; the
  path list `guard-paths.json` is a check of the package, `path_list.py`, which reads a command
  without `shlex`; and the sandbox lift is the check `sandbox_lift.py`, which lifts a command only
  where the whole line matches a closed grammar and Claude Code's sandbox rule lifts it. The guard
  answers as before, `deny`, `force_ask` for an ask and `ask` for a pass, and a `run_command` that
  it does not deny carries the `BypassSandbox` of the lift. It spawns no guard script, so a command
  of 1 MiB is decided within the 15 s of `hooks.json` with no program spawned but `git`. Its
  decisions tighten in a few places, each a record of `tests/guard/corpus.jsonl` with its reason:
  `multi_replace_file_content` meets the `edit` and `ask` lists (K87, and that half of K103); a
  `#` inside a word, a backslash-newline inside a word and a comment that ends in one are read as
  the shell reads them (K89, K90, K91); a command of more than 1 MiB, or one that holds a lone
  surrogate, is refused; and a call with no workspace path has no working directory, so a relative
  path of it, a relative word of a command among them, is refused. A record of
  `rm -rf '/\<newline>'` covers the backslash-newline inside single quotes (K93).

- **The profile takes a `[setup]` table of the machine's frontends, components and `develop`, and
  `harness install` installs only what it chooses.** `frontends` lists the layers to install, of
  `claude`, `opencode`, `omp` and `antigravity`; `components` lists `julia`, `rtk`, `jq`, `iterm`,
  `jobs` and `dotfiles`, of which `julia` makes `install` install the Julia environment and
  `doctor` check its packages; `develop` moves into the table. Without `[setup]`, every frontend
  and component is chosen, as before. A machine without OpenCode or Julia now installs with
  `frontends` and `components` that leave them out, where before the install stopped for a missing
  `~/.config/opencode` and needed Julia. An empty `frontends` installs no layer, and the Python
  environment is synced on every machine. A frontend's layer holds the same files whichever others
  are chosen; without `claude`, the files that OpenCode, oh-my-pi and Antigravity copy from the
  Claude Code layer come from its sources, and that layer reads and writes nothing below
  `~/.claude/`. An
  unknown name, a name given twice, a missing `frontends` or `components` and an unknown key of
  `[setup]` exit 2 with one line that names it. `harness doctor` reports a layer of an unchosen
  frontend that is still on disk as a WARN that names `[setup]` and the frontend, and an unchosen
  frontend whose plan refuses as a WARN that names the refusal, and removes nothing; its OpenCode directory check is SKIP without `opencode`, and its Julia packages SKIP
  without `julia`. A `develop` at the top level of the profile now stops every subcommand with
  exit 2: move the line `develop = true` into `[setup]`, which then also needs `frontends` and
  `components`, as `examples/profile.toml` shows.

- **`skills/build-part/edges.md` names three more edge classes from the P2 loop.** A signal
  handler that raises inside a wait on a child, so that `subprocess.run` kills a child that holds
  a lock; a port of a shell script where a program that cannot start raises `OSError` past every
  check, where the shell went on to the next one; and a CI stub written at the path of a program
  that the same job then runs for real. `plan-parts` writes a part's *Decided at the
  edges* from this list, so the next part of each kind decides these before its build.

- **`skills/build-part/edges.md` names two more edge classes from the P1 loop.** A port whose
  messages print a parsed value in the spelling of its own language, where the source language
  spells a list, a mapping entry or a float another way; and a decided edge on a parsed value that
  the port checks for one node kind only. `plan-parts` writes a part's *Decided at the edges* from
  this list, so the next part of each kind decides these before its build.

- **The wiki lint is `harness wiki-lint`, in Python, and the prose repositories' hook is Python
  too.** `lib/harness/wikilint.py` replaces `scripts/wiki-lint.jl` with the same checks, messages,
  line format, totals and exit statuses; over the four prose trees it prints the same output and
  runs in about a second, where the Julia program took about 3.6 s. It reads the
  frontmatter with PyYAML, the harness's first runtime dependency, through a `SafeLoader` that
  refuses a duplicate key (an ERROR on the key's line) and warns on a value that YAML 1.1 converts,
  such as `draft: no`; a block that does not parse is an ERROR on PyYAML's line, and `verified:`
  is a `YYYY-MM-DD` text, so `2026-9-1` is an ERROR. `githooks/pre-commit-wiki` runs
  `harness wiki-lint --quiet`, and in a repository whose staged `pyproject.toml` holds
  `[tool.ruff]` also `ruff format --check`, `ruff check` and `basedpyright`. Run
  `harness install --apply` to add PyYAML to the environment, then `harness wiki-lint-hook --apply`
  to install the hook.

- **`launchagents/claude-autocommit` and `.githooks/pre-push` are Python programs, standard library
  only, with the behaviour of the bash scripts that they replace.** The script keeps its options,
  environment variables, exit statuses, lines, lock, commit message and commit by pathspec, writes
  no temporary file, and removes its lock on a SIGTERM too. A SIGTERM goes on to the running git,
  which removes its own `index.lock`, and the run ends after that git. It now refuses a value of
  `CLAUDE_AUTOCOMMIT_QUIESCE_MIN`, `CLAUDE_AUTOCOMMIT_MAX_DELETIONS` or `CLAUDE_AUTOCOMMIT_PUSH`
  that is not an integer, and a run without git, with one `ERROR:` line and exit 1, and a git
  command that takes longer than 10 minutes gets a SIGTERM and ends the run with one `ERROR:` line
  and exit 1. A path whose name is not UTF-8 is printed as its bytes in every locale. The plist and
  the systemd unit run it on the interpreter of the harness's Python environment,
  `~/.local/share/research-harness/python/bin/python`, and CI's job `systemd` puts a stub there
  after it renders the units.
  Python cases of `harness test`, in `lib/harness/autocommit.py`, replace
  `launchagents/claude-autocommit-test.jl`, with its seven cases under their titles and 36 more,
  so the script's tests run on every machine without Julia; julia.yml drops the file and its
  `launchagents/**` trigger. The pre-push hook runs its checks in the same order with the same
  lines, parses as Python 3.9, so that the `python3` of macOS refuses a push with the hook's own
  line, and refuses a push whose git, gitleaks or tool run takes longer than an hour. A program
  that it cannot start prints one line and fails its check, and a SIGTERM or a SIGHUP removes its
  clone, as the bash hook did. A push
  without any `python3` on the `PATH` now fails with git's own message, as the hook cannot start.
  ruff checks both files, and shellcheck no longer reads them.

- **Claude Code runs one guard program, `hooks/guard/`, in place of the eight guard scripts.** On
  the `Bash` matcher, the directory and worktree tools and the Kaimon tools, the settings template
  runs `<python> ~/.claude/hooks/guard --from claude || exit 2`; the `Bash` group keeps
  `rtk hook claude` first, and the Edit matcher keeps `edit-scope.py`. The guard turns the payload
  into a neutral call, runs one module per check, and answers the first of `deny`, `ask`, `allow`
  and `pass` with the reason of the check that gave it, so a payload where one check asks and
  another refuses is refused. It fails closed where the scripts failed open: it refuses a payload
  that is not UTF-8 or not a JSON object, one without a `tool_name` or a readable `tool_input`, a
  command of more than 1 MiB, a command whose check must resolve a path against a working
  directory that the payload does not name (a relative write target, a recursive `rm` of a
  relative path, a `git rm` or `git merge`, a `git init` or `git clone`), and a call on which it
  raises; a guard that cannot start refuses the call through `|| exit 2`. It reads a command
  without `shlex`: a `#` inside a word and a backslash-newline are read as the shell reads them.
  A check of a shell command reads each path through `hooks/guard/paths.py`, which reads each
  directory and name once in each mode and asks each directory once whether it holds a `.git`, and
  the write check asks git once per work tree. The probe counts the reads of ten commands of 1 MiB,
  a long `cd` word, many `rm` operands and many `git init` outside a work tree among them, each at
  most two or three reads per distinct name plus a constant, and finds no file-system read
  elsewhere in the package but a few named ones. On a Linux CI runner the guard decides each of
  the probe's 23 timed commands of 1 MiB within 2.7 s, and it stops at the first check that
  refuses. `tests/guard/corpus.jsonl`
  holds 429 payloads, each case of the scripts' probe among them, and the probe's `commands` group
  runs them through the guard; each payload that the guard decides otherwise than the scripts names
  its reason there, and none is decided more loosely. `hooks/directory-scope.py` is removed; the
  seven scripts that oh-my-pi, OpenCode and Antigravity run stay as they are.

- **`skills/build-part/edges.md` names five more edge classes from the B3 and B1 loops.** A map
  that reuses a source text keyed by the value, which two readers read differently (`-0` and `0`);
  a second reader that decides a certainty but has a narrower domain and does not fail closed; an
  error located by a walk of the text in another order than the parser's; a spec check that reads
  the output of a command whose option sends the lines to a file; and a lookup by name through a
  view that leaves the field out. `plan-parts` writes a part's *Decided at the edges* from this
  list, so the next part of each kind decides these before its build.

- **Three new modules read JSON, merge into a JSON file that another program owns, and write a
  private file: `jsonio`, `ownedjson` and `fsutil`.** `jsonio.loads` and `jsonio.load` refuse,
  with the line, what Python's `json` accepts and another program reads otherwise: a key twice in
  one object, `NaN`, `Infinity`, a number that overflows and a nesting deeper than 200; they also
  refuse an empty text, a byte order mark and a top level that is not an object.
  `ownedjson.merge` changes only the values that a change sets and keeps every other byte of the
  file, a minified layout and CRLF line ends too, and refuses a file that it cannot keep.
  `fsutil.write_private` gives the file its mode before the first byte is written, so a file that
  it writes is never readable under the umask's mode. Each module has its cases in
  `harness test`; no caller uses them yet.

- **Antigravity's size check counts only the global file and the always-on rules against the
  80,000-byte budget.** A rule with `paths` loads only for a matching file, so it is not in the
  budget that Antigravity's always-on and global rules share; it still keeps the 24,000-byte cap
  and the include check. Before, `harness install` refused a tree whose rules together passed
  80,000 bytes, and installed nothing, although its always-on texts were far below the budget.

- **`skills/build-part/edges.md` names seven more edge classes that the loops found late.** A
  post-PASS fix committed on top of a release commit, a page that a branch makes false outside the
  part's file list, a cost premise that times a generated function's build and never calls it, a
  docstring `@extref` link where the docs define no inter-links, a text fix generalised from one
  verified instance to its neighbours, an allocation reading through an entry point that rebuilds
  its state, and a page sentence that has `@docs` render a name that moved to another package.
  `plan-parts` writes a part's *Decided at the edges* from this list, so the next part of each kind
  decides these before its build.

- **The profile and `models.toml` load into frozen dataclasses, and a broken file stops the
  subcommand with one line that names the file, the key and the type.** An unknown key, a
  `[setup]` table among them, a missing required key, a value of the wrong type and an empty
  required list exit 2 before any other file is read; before, `harness get` accepted each of
  them, and a mistyped key read as missing. The required keys are `memory_project`, `tree_agents`,
  `org`, `repository_roots` and `leak`; every other key is optional with a default, and `harness`
  defaults to the running checkout. The loader refuses the retired keys `extra_domain`,
  `opencode_providers` and `omp_providers` for every subcommand that reads the profile.
  `harness install` checks the whole of `models.toml` before it plans any frontend: a table that
  no frontend reads, a key of `[claude]` or `[antigravity]` that is no tier, a `[claude]` without
  a tier and a value of the wrong type exit 2; each table is optional. `doctor` reports a profile
  without `tree_agents` as a FAIL of its `profile` check. `lib/harness/profile.py` passes
  basedpyright in strict mode and leaves the baseline; the readers in `lib/` and `adapters/` read
  attributes. `harness get develop` prints `true` or `false`; before, it ended in a traceback for
  `develop = true`. A profile that `harness get` loaded before can now stop with exit 2: run
  `harness get org` once after the update, and remove or rename each key that it names.

- **A Python part runs on `python-builder` and `python-critic`, and `rules/python-code.md` loads
  on every `.py` file.** `build-part` picks the pair by the `**Language:**` line of the part's spec
  header, which `plan-parts` writes for every `build` part beside `**Tier:**`; without the line, a
  repository with a `Project.toml` gets `julia-builder` and `julia-critic`, one with only a
  `pyproject.toml` the Python pair, and one with neither `part-builder` and `part-critic`. The
  Python pair has the Julia pair's tiers; its gate is `harness test`, ruff and basedpyright, and
  its named mutants run with `harness mutate`. The rule names each idiom of the strict profile with
  the tool that enforces it, and `docs/src/development.md` gives the reasons. `python-critic` has a
  council in `examples/models.toml`, which the round-1 text of OpenCode and oh-my-pi names, and
  the OpenCode and Antigravity rule tables list the rule.
  `plan-parts` gives a facts section longer than 150 lines a summary that the spec bundle copies
  in place of the section. A case of the `docs` part reads the skill's dispatch table for each set
  of manifests. Run `harness install --apply` to install the two agents and the rule.

- **`rules/changelog.md` sends a decision for a repository on GitLab into the `Tasks/` file of the
  work that raises it, not to a standing `Tasks/Decisions pending.md`.** A queue of decisions cut
  off from their work is easy to overlook, and the decision loses the context it needs. The rule no
  longer cites a task file that the repository does not hold, so K73 lists three files, not four.

- **Three edge classes that a part finds late.** A manual page's bare `@ref` to a binding its package does not export, a testset label that states more than the testset shows, and a `KNOWN_ISSUES.md` entry that attributes a `core` file's budget overrun to the branch without a paired measurement of the base.

- **`harness mutate SPEC` runs named mutants of the Python code.** The spec is a TOML file with
  one table per mutant: `file`, an `anchor` text on one line of it, an `old` text that occurs once
  after that line, its `new` text, and the `tests` parts of `harness test` that should kill it.
  Each mutant is applied alone to a scratch copy of the checkout, which is a git repository, runs
  `harness test` with its parts and is reverted; the command prints `killed`,
  `killed (timeout)`, `SURVIVED` or `invalid` (a mutated file that `ast.parse` refuses) per
  mutant, and exits 1 when one survives or is invalid. A spec that cannot be applied, or a copy
  that fails the spec's parts unmutated, stops the run with exit 2 before any mutant runs. The
  checkout and its `.git` stay as they are. A named mutant no longer has to be applied and
  reverted by hand.

- **The type errors of standard mode, the `subprocess.run` calls without `check=` and the blind
  `except`s are fixed outside the guard files, and both records of the strict profile shrink.**
  Every `subprocess.run` names `check=`: `check=False` where the code reads the exit status or
  tolerates a failure, `check=True` where it relies on success. Each `except Exception` outside a
  test case's `case` helper names the exceptions it handles. `hooks/install-drift.py`,
  `hooks/prompt-log.py`, `lib/harness/fmt.py`, `lib/harness/frontends.py`,
  `lib/harness/script_cases.py`, `lib/harness/update.py` and the five tests of
  `examples/dotfiles/tests/` meet the whole profile and leave both records; the baseline goes from
  12,195 to 10,682 entries. `hooks/prompt-log.py` logs to a `LOG` with no directory part, such as
  `LOG=p.jsonl`, in the working directory, where it logged nothing before. The records rule in
  `pyproject.toml` and the development page is now the line rule: the lines that a change adds or
  changes meet the profile with both records removed, a new module is in neither, and a module
  leaves a record when its last entry there goes.

- **The pre-push leak check of a branch skips the commits that a branch of origin holds.** A
  branch that merged a newer `main` sent `main`'s own commits through `harness leaks`, and GitHub's
  merge messages ("Merge pull request #N from <owner>/…") refused the push although the tree had
  no hit. The range is the local commits that neither the remote SHA nor `refs/remotes/origin/*`
  holds; a commit there is on the remote already. Two new cases of the branch checks: an existing
  branch that merges `origin/main` passes, and one whose own new commits add the leak string is
  refused.

- **A `git merge` in a worktree runs without a prompt.** `rm-scope.py` asks for a `git merge`
  only outside `~/Research/.worktrees/<name>/` or aimed at another repository, and there not for a
  plain `--ff-only` or `--no-edit` merge. The settings template allows `git merge *` in place of
  its three merge grants and drops the eight `ask` rules of `--no-ff`, `--squash`, `--no-commit`
  and `-m`; `--abort` and the `git -C` forms keep theirs. The merge of `origin/main` into a pull
  request's branch asked 11 times in 23 days of the prompt log, and is local and undone by
  `git reset --hard ORIG_HEAD`. A broken `rm-scope` fails open: a named merge in a main checkout
  then runs unasked.

- **An edit of a git hook or a CI workflow in a worktree asks once per session, not on every
  edit.** The new hook `edit-scope.py` asks before the first edit below `.githooks/` or
  `.github/workflows/` in a worktree; its `PostToolUse` run records the approval in
  `~/.claude/logs/edit-scope.jsonl`, and later edits there in the same session run unasked. A
  main checkout asks on every such edit. The settings template drops the two `Edit` asks of these
  paths, which would outrank the hook, adds an `Edit` deny of `~/.claude/logs/`, and registers
  the hook on `Edit|Write|MultiEdit|NotebookEdit`. OpenCode, oh-my-pi and Antigravity keep asking
  on each edit. In 23 days of the permission-dialog log these edits made 241 lines, 151 of them
  in worktrees; one approval now grants the session every later edit of these files in that
  worktree, and a hook that does not run lets them all through.

- **`skills/build-part/edges.md` names the edge of new code under a generated suppression
  record.** A per-file ignore table or a type-checker baseline that a branch writes suppresses by
  file and code, so the branch's own new lines in a covered module pass with findings that the rule
  for new code forbids. A critic checks the added lines with the generated record removed.

- **The Python code follows a strict profile, which a new pre-commit hook, the pre-push hook and
  CI enforce.** `pyproject.toml` configures ruff at line length 110 with the rule families
  `E F W B BLE TRY PTH S UP SIM RET C4 PERF PL RUF ARG FBT DTZ N TID`, a ban of `os.system` and
  `os.popen`, and basedpyright in strict mode for Python 3.14. One commit formats the whole tree
  with `ruff format`, and `.git-blame-ignore-revs` names it. The safe fixes of `ruff check --fix`
  are applied; the remaining findings are recorded per file in `pyproject.toml`, and the strict
  errors in `.basedpyright/baseline.json`, so the checks pass and a module leaves the records when
  a change touches it. `.githooks/pre-commit` runs `ruff format --check`, `ruff check` and
  `basedpyright` on the staged files, with the tools of the harness's Python environment, and
  refuses a commit that fails one, or that it cannot check because the environment lacks a tool:
  set `develop = true` in the profile and run `harness install --apply`. The pre-push hook runs
  the same three checks on a push to `main`, and CI's new job `strict` runs them on every push and
  pull request. A case of `harness test` fails when a hook or a guard imports a module outside
  the standard library.

- **`julia-branch-verifier` shuts down the Kaimon session it starts.** It has `manage_repl` and stops its own session before it returns, so a pre-PR gate no longer leaves a Julia process running for the user to find.

- **`julia-branch-verifier` keeps a finding the branch causes out of *Pre-existing, adjacent*, and reports the release bump on a `Release:` line.** A diff-caused finding goes under *Fixed* or *Unresolved*, so the section that says "not caused by this branch" is true. The bump that a rename or a signature change needs is not a defect: it reaches the PR body on its own line and does not stop the PR.

- **`build-part` runs the spec checks of a spec-delta part with `--out` below `$TMPDIR`.** The
  sandbox refuses a `.claude` directory below `~/Research/.scratch`, so a check that runs a
  scratch `harness install` failed there with `Operation not permitted`, and the gate reported a
  failure that was not the part's. The same checks pass with the output below `$TMPDIR`.

- **`wiki-lint.jl` does not report an unwritten link inside a record.** `link-unwritten` skips
  `Tasks/Archive/`, `Tasks/Evidence/` and every directory with a `.lint-records` file, as the path
  and line-citation checks do: a record is never edited to write the page its marker named. The
  other link checks still read records. On the corpus, the 13 warnings in the three marked
  directories go to 0, and no other count changes (244 to 231 warnings).

- **The hooks, CI and the pre-push hook run on the harness's Python environment.**
  `harness install` writes the command of each Python hook in `~/.claude/settings.json` and in
  Antigravity's `hooks.json` as the environment's interpreter, by its absolute path, then the
  hook, each one shell word, so a hook no longer runs on whatever `python3` comes first on the
  `PATH`, and a home path with a space no longer splits a command. Each hook keeps its shebang
  `#!/usr/bin/env python3` for a run by hand. Under Claude Code a guard whose environment is
  missing fails to start, and Claude Code lets the tool call go on. CI's job `python` installs
  uv 0.13.5 with a pinned `astral-sh/setup-uv`, runs `uv sync --locked --no-dev` into the
  environment that `bin/harness` reads, writes its stamp, and runs the suite and the compile check
  on it; the job on the latest 3.x only warns. The pre-push hook runs `bin/harness test` once, in
  place of a second run on `python3.14`, and the compile check on the environment's interpreter.

- **`skills/build-part/edges.md` names the edge of a value read out of a live cache.** A value
  that a step reads out of its cache and stores beside the solution aliases the cache, so every
  stored entry ends up equal to the last one, and a test whose fixture gives each step the same
  value cannot see it. `plan-parts` writes a part's *Decided at the edges* from this list, so the
  next numerical part decides the copy and a step-dependent fixture before its build.

- **`skills/build-part/edges.md` names two more edge classes that the M7 loop found late.** A
  decided bound whose evidence was measured in another metric — the clause said "2e-6 absolute"
  while the audit's gradient column is a relative difference, so no correct implementation met it
  on gradients that reach 1e5 — and a testset moved into an existing `for T in REAL_ELTYPES` loop of
  a file that seeds once, which moves the draws ahead of the networks the file already built and
  flips a seed-dependent comparison elsewhere in it. `plan-parts` writes a part's *Decided at the
  edges* from this list, so the next part of each kind decides these before its build.

- **`julia-branch-verifier` stops only on a `blocker`, a `bug` or a `correctness-risk`, and leaves
  a choice its prompt states as deliberate.** A `quality` or `nit` finding is fixed or reported,
  and never makes the verdict `stop and ask`. When the prompt names a wording, a pattern or a rule
  as the author's choice, the verifier reports a disagreement instead of editing the line. In
  five pre-PR runs, one verdict stopped on a blank line in a changelog list, and two fixes undid a
  choice the caller had specified; each caller reverted the fix.

- **`wiki-lint.jl` checks backticked paths that contain spaces, skips records, and counts a
  backticked path as a link.** A space no longer excludes a span from the path check, because most
  directories under `Projects/`, `Papers/`, `Books/` and `Talks/` have spaces in their names; the
  exclusion hid a line citation past the end of its file. A span that does not resolve whole is
  checked again up to its first flag (` -x` or ` --x`), so `script.jl --apply` names
  `script.jl`, while a file name such as `latexmk -C deletes the built PDF.md` still resolves
  whole. The path and line-citation checks skip `Tasks/Archive/`, `Tasks/Evidence/` and every
  directory that holds a `.lint-records` file, for the reason they skip a `CHANGELOG.md`. The
  orphan check counts a backticked path to a page, or to a directory at least two levels below the
  vault root, as an inbound link, so the files of an evidence directory that a note names are no
  longer reported. On the corpus, with three marked directories and the pointers fixed, the
  warnings fall from 896 to 246.

- **`harness` runs on a Python environment of its own, made by uv from a committed `uv.lock`,
  and needs Python 3.14.** `bin/harness` refuses a Python below 3.14 with one line. Its first run
  outside a session runs `uv sync --locked --no-dev` into
  `~/.local/share/research-harness/python/` (`$RESEARCH_HARNESS_PYTHON`) on Python 3.14
  (`UV_PYTHON` overrides it), and every command then runs on that environment's interpreter:
  `bin/harness` starts itself there with the same arguments. A sync that fails removes the
  environment that it made. uv comes from the `PATH` or `~/.local/bin`; on Linux without it,
  `bin/harness` fetches the pinned uv 0.13.5 into `~/.local/bin` and checks its sha256. A
  session never runs uv: without the environment it runs the command on the current interpreter
  and prints one line that names `harness install --apply`. `harness install` plans the
  environment as one line, `python environment`, and `--apply` syncs it, with the `dev` group of
  ruff and basedpyright where the new profile key `develop = true` is set. `harness doctor`
  checks the environment and uv, and its minimum of Python is 3.14. CI and the pre-push hook run
  `bin/harness` on 3.14 in place of 3.11, and CI's 3.x job makes the environment on that job's
  Python.

- **`skills/build-part/edges.md` names three more edge classes that critics found late.** A
  guard's phrase that a library error also writes, such as "a matrix of size" in Base's
  matrix-product error, so a substring test passes when the guard is removed: assert the whole
  message with an anchored pattern. A device claim read from a `JLArray` run, such as a
  `KNOWN_ISSUES.md` entry that calls an `lu!` path host-only: a `JLArray` raises "Scalar indexing is
  disallowed" and Metal runs the path, so the entry was false.
  A `KNOWN_ISSUES.md` number that `main` or an open pull request takes while a branch is open.
  `plan-parts` writes a part's *Decided at the edges* from this list, so the next part of each kind
  decides these before its build.

- **`skills/build-part/edges.md` names three more edge classes that critics found late.** A file
  that an installer copies into another repository and that fails that repository's own gate; an
  empty base in `git diff BASE...HEAD`, which git reads as `HEAD...HEAD`, so a selection of
  changed paths passes on no evidence; and a child started in a session of its own, which a
  SIGTERM or SIGHUP of its parent leaves running. `plan-parts` writes a part's *Decided at the
  edges* from this list, so the next part of each kind decides these before its build.

- **The core instructions ask for one Kaimon session per project, reused, and a report in place
  of a second start.** A Kaimon server that has started many sessions loses the replies of new
  ones or hangs them before they serve, and agents that met such a session started another, which
  failed the same way.

- **The selftests read `skills/` and `rules/` of the repository by the install's own rule, and CI
  runs the suite once more with an empty `HOME`.** Two Antigravity cases listed `skills/` with
  `iterdir()`, so a hidden directory there that `.gitignore` ignores, such as the `.claude/` that
  Claude Code leaves in a checkout, counted as a skill that the install skips, and the two cases
  failed on that checkout and passed in CI. The new helpers `skill_names` and `rule_names` of
  `lib/harness/install_cases.py` read a directory through `install.source_files`, which skips
  hidden names, and the Antigravity and oh-my-pi cases use them. The `units` cases render the
  dummy profile with its dummy home, not the process's `HOME`, which put each unit's `PATH` below
  `$TMPDIR` when `HOME` lay there. The new `empty-home` job of CI runs `bin/harness test` on
  Python 3.11 with `HOME` set to a new empty directory.

- **`harness test` runs its cases as parts, each in a process of its own, at most `--jobs N` at
  once, and can run a selection.** The parts are the modules and adapters with cases, seven
  groups of the hook probe (`probe:<group>`), five groups of `doctor`'s cases (`doctor:<group>`)
  and the contract sweep. `harness test NAME ...` runs the named parts, `--changed BASE` the parts
  that own a path of `git diff BASE...HEAD`, and `--list` prints a selection without running it;
  `docs` and `sweep` run in every selection. `--jobs` defaults to half the CPUs, and `--log FILE`
  keeps the full output in a file and prints only the `BAD` lines and the summary. A part that
  crashes or runs longer than 300 s counts as one failed case, and the run goes on. At most two
  runs share a machine, by two `flock` slot files; a third waits. `hooks/probe.py GROUP ...` runs
  single groups of the probe, and with no argument it still runs every group.

- **The Julia packages' `pre-commit` and `pre-push` hooks are each one Julia program,
  `githooks/pre-commit.jl` and `githooks/pre-push.jl`, behind a short bash launcher.** A commit
  started `julia` up to four times and loaded JuliaFormatter in a process of its own; it now
  starts `julia` once, and only the load test runs in a child process, started with
  `Base.julia_cmd()` in the package's environment. Without `julia` on the `PATH`, each launcher
  prints one line and refuses; without `fatou`, the lint stage prints that it is skipped. The
  60 s limit of `fatou lint` is a Julia timer and holds on every system, so the harness no longer
  needs `timeout`: `harness doctor` no longer checks for it, and the macOS setup page no longer
  installs `coreutils`. On an interrupt, `pre-push` passes the signal to its suite's process
  group and waits for it. `harness githooks` installs the two programs beside their launchers, and
  `githooks/pre-commit-test.jl` now also covers the NFC stage, the lint stage and `pre-push`.

- **A branch adds its changelog entry as a fragment in `changelog.d/`, not as an edit of
  `CHANGELOG.md`.** Two open pull requests that each added an entry at the top of `## Unreleased`
  conflicted there, and each merge forced a rebase of the other branch. A fragment is a file of its
  own, `changelog.d/<branch name with / as ->.md`, so two branches no longer touch the same lines;
  `changelog.d/README.md` gives the form. `harness changelog` prints the `## Unreleased` block that
  the fragments make, newest first by the date of the commit that added each, and exits 1 when
  there is one; `harness changelog --apply` writes the block at the top of `## Unreleased` and
  deletes the fragments, at a release. An empty fragment, one of whitespace, one with a carriage
  return or one that is not UTF-8 stops both with exit 2. On a pull request, the new `changelog`
  job of CI runs `harness changelog --check` against the base: it fails when the branch changes a
  file below `lib/`, `hooks/`, `adapters/`, `bin/`, `scripts/`, `githooks/`, `agents/`, `skills/`
  or `rules/` and adds no fragment. `rules/changelog.md` says that a repository with a
  `changelog.d/` takes a fragment.

## Unreleased

- **Under oh-my-pi, `gh pr create` in an own organisation runs unasked when it runs alone.**
  oh-my-pi's `allow` matches only a whole command with no `;`, `&`, `|`, redirection or `$`, so a
  `cd … && gh pr create --repo <owner>/…` or a trailing `| tail` fell to the final `prompt` pattern.
  In two weeks of sessions, 60 of the 71 `gh pr create` calls that asked named an own organisation
  correctly. `OMP-DELTA.md` says to run such a command alone with the `cwd` argument, and no longer
  lists "no `cd … &&`" among the Claude Code rules that do not bind.

- **The settings template allows `WebSearch`.** It asked in `default` mode only, 3 times in 23
  days of the prompt log; its query leaves the machine as a `WebFetch` URL does. No `ask` or
  `deny` rule names the tool.

- **`run-tests.jl` takes the path of a test file relative to the package root, too.** A unit
  `test/utils.jl` named no file, because a path was read relative to `test/` alone: the run
  stopped with exit status 2 and "no test file is the group, the path or the label of …", and ran
  nothing. A path unit is now read relative to `test/` where that is a file, and else relative to
  the package root; an absolute path and a path with `..` named the file already and still do.
  `mutate.jl` reads its units through the same function. The error message names the accepted
  forms. Of the new checks in `run-tests-test.jl`, the `test/`-prefixed unit and the message fail
  before the fix; the absolute, `..` and nonexistent units are regression guards.

- **Under Antigravity, Julia runs through Kaimon.** `ANTIGRAVITY-DELTA.md`, which the install
  writes as Antigravity's global `GEMINI.md`, gains a section that says so. The app's sandbox
  cannot start `julia`: its launcher and depot lie outside the workspace, and the guard keeps
  `julia` in the sandbox. A probe in the app mounted `~/.juliaup` (read) and `~/.julia` (write):
  julia then started only after the installed `write_file` deny of `~/.julia/juliaup/juliaup.json`
  was removed, because in the app such a deny also hides the launcher's lock file beside it. So no
  grant for `~/.julia` is rendered, and an agent runs Julia code through Kaimon's `ex`, or returns
  the shell command to its caller. Shell `julia` under Antigravity waits for the outer sandbox.

- **Antigravity's sandbox keeps a command out of `.git/hooks` and `.git/config` of each repository
  that exists at install time.** Claude Code's sandbox covers these paths in every repository, a
  new one too. A probe in the app showed that a sandboxed command could write both in a repository
  of the workspace; the guard lifts `git` out of the sandbox, where it would then run a planted hook
  or alias. `harness install` now renders each entry of the settings template's
  `sandbox.filesystem.denyWrite` at or below the research root as a `read_file(<path>)` deny in
  the CLI's `permissions.deny` and the app's deny grants, after the other denies and each once. An
  entry outside the research root renders nothing: the app's sandbox mounts only the workspace. A
  probe showed that a `write_file(<path>)` deny hid much more of the sandbox than its path, while a
  `read_file` deny of `<repo>/.git/hooks` and `<repo>/.git/config` blocked the read and both
  writes there and left the rest of the workspace readable. The app honours no wildcard in a path,
  so an entry `~/Research/**/<rest>` becomes one rule for each directory at or below the research
  root that holds a `.git` directory, walked as `harness trust` walks it; a worktree is covered by
  its main repository. Any other entry with a wildcard whose directory before the first wildcard
  is the research root, above it or below it, gives a warning and no rule. One warning of the dry
  run names the number of repositories covered, so a new clone shows as a change at the next
  install.

- **`scripts/julia-update-test.jl` runs on ubuntu-26.04.** Its stand-in for the Kaimon server was
  a copy of `sleep` named `julia`. On ubuntu-26.04 `/usr/bin/sleep` is a relative symlink to
  uutils' multi-call binary: the copied link dangled (`chmod` ENOENT), and a copy of the file, named
  `julia`, exits at once, so the script saw a server that "ended before its binary was read". The
  stand-in is a copy of `perl` that runs `sleep 600`, which does not depend on its file name. On
  Linux, `with_server` fails a case whose stand-in died, because some cases accept "ended" as an
  answer and passed by chance. On macOS the stand-in still dies when its file is removed (macOS
  sends SIGKILL), which changes nothing there: the `ps` stub stands for the process.

- **Antigravity's guard hook decides the sandbox of each command, so `git` and `gh` work in the
  app.** An allow rule such as `command(git)` lets a command start with no dialog, but it still ran
  in the app's terminal sandbox, where `git` could not read `~/.gitconfig` and stopped with exit
  128. `adapters/antigravity/guard.py` now answers each `run_command` that it does not deny with
  `"overwrite": {"BypassSandbox": …}`: true when `top_level` of the installed
  `sandbox-semantics.py`, Claude Code's rule for `sandbox.excludedCommands`, lifts the command
  (every part led by `git`, `gh`, `glab` or `ps`, and no file redirected) and none of the guard's
  screens applies, false otherwise. The first screen lifts only a line that sh, bash and zsh split
  into the same parts: words of plain characters, single-quoted text and double-quoted text with no
  `$`, backtick, `\` or `!`, joined by `&&`, `||`, `;` or `|`, with `2>&1` as the one redirection.
  So a `$`, a backtick, a backslash, a glob, a brace, a non-ASCII character or a newline outside
  quotes keeps a `git` or `gh` line in the sandbox, and an ANSI-C quote `$'…'`, which the rule's
  parser ends in another place than the shell, cannot hide a next command. The other screens keep
  in the sandbox a line with a `#`, which hides the next line from the rule; a line with a NUL; a
  substitution behind `gh`; a `git` path argument that `sandbox-semantics.py` screens; an
  assignment or a path in front of the program; and a `git` option such as `-c` or `--git-dir`,
  which can run another program or name another repository. `git -C` is lifted. A `git` or `gh`
  line that holds a `#`, such as `gh pr create --title "Fix #12"`, therefore stays in the sandbox;
  keep the `#` in a file passed with `--body-file` or `-F`. A probe in the app showed that any
  command that an allow rule covers, `julia --version` among them, leaves the sandbox with no
  dialog when the agent sets `BypassSandbox`; the guard therefore also forces false on every other
  command. A deny and a call of another tool carry no `overwrite`. `ANTIGRAVITY-DELTA.md` tells the
  agent not to set `BypassSandbox` itself. `hooks/probe.py` covers the lifted and the sandboxed
  commands, each screen, a subagent's own `Cwd`, the agent's own `BypassSandbox`, a deny, the other
  tools, a rule read from the installed file, and no bytecode cache in the installed `hooks/`.

- **`scripts/julia-update-test.jl` runs on ubuntu-26.04.** There `/usr/bin/sleep` is a relative
  symlink, so the fixture's copy of it dangled and every case with a live server failed on
  `chmod` (ENOENT). The fixture copies the file the link names, and starts it through `bash`'s
  `exec -a sleep`, because a multi-call coreutils binary chooses its tool by `argv[0]`. A control
  with a relative-symlink `sleep` first on the PATH fails the old fixture in 10 cases and passes
  the new one, 55 of 55, on macOS.

- **`bibliography` is no longer a fixed repository of the research tree.** The example tree keeps
  its citation keys and the tools that build the shared bibliography in `Library`, and the shared
  `.bib` in `Latex`. `WIKI_REPOSITORIES`, and with it the fixed repositories of `harness clone` and
  `harness repos`, is `Knowledge`, `Environment`, `Tasks` and `Library`; `wiki-lint.jl` lints those
  four trees, and `pre-commit-wiki` says so. A `bibliography` key in `repositories.toml` is an
  error: remove it before the next `harness repos`. `wiki-lint.jl` still reads a
  `` `Bibliography/…` `` span as a path, so a stale reference shows as a dead path.
  `literature-scout` checks `~/Research/Latex/shared.bib` and the manuscripts' own `.bib` files for
  duplicates, and marks one as "already in a .bib". The examples and the docs follow.

- **`harness doctor` checks the Kaimon token when Antigravity is installed.** Antigravity's
  `mcp_config.json` gets the token from `~/.config/kaimon/auth-token`, but the doctor skipped the
  check on a machine with neither OpenCode nor oh-my-pi, saying that only they read the file. It
  treats Antigravity as installed when `~/.gemini` is a directory, as its adapter does, so a
  missing or empty token, or one of a mode other than 600, is a FAIL there too. Three new cases cover Antigravity
  alone with a token, without one, and a `~/.gemini` that is a file.

- **Kaimon's bearer token lives in `~/.config/kaimon/auth-token`, not `opencode-token`.** OpenCode,
  oh-my-pi and Antigravity all read the file, so its name no longer names one frontend. The three
  adapters, `harness doctor`, the read and sandbox denies of the settings template, OpenCode's
  `guard-paths.json` and permission denies, and the setup pages use the new path. An existing
  install moves the file before its next `harness install --apply`:
  `mv ~/.config/kaimon/opencode-token ~/.config/kaimon/auth-token`. An install applied before the
  move leaves the old file with no deny that protects it, and the Kaimon entries with no token.

- **Floating-point differences up to at least `8 ulp` never block, and the package compatibility
  floor is Julia 1.12.** `skills/build-part/evidence.md`, `skills/build-part/edges.md`,
  `agents/julia-critic.md`, `agents/part-critic.md`, `agents/julia-pr-reviewer.md`,
  `agents/arbitrator.md` and `rules/julia-tests.md` state that a floating-point difference of one or
  a few ULPs — at least up to `8 ulp`, `8 * eps(real(T))`, across platforms, architectures, Julia
  versions or compilation contexts — is acceptable and never fails a clause or blocks a round; when
  a test or a critic fails only on a difference of a few ULPs, the arbitrator chooses `test round`
  rather than `park`. `rules/julia-code.md`, `rules/julia-tests.md`,
  `skills/julia-package-audit/SKILL.md`, `skills/julia-performance/SKILL.md`,
  `skills/build-part/evidence.md`, `skills/build-part/edges.md`, `agents/julia-test-runner.md`,
  `agents/julia-load-doctor.md` and `agents/julia-perf-analyst.md` state the Julia 1.12 package
  compatibility floor and drop 1.10- and 1.11-only floor workarounds.

- **A settings file nested just deeper than the second parse reads exits 2, not with a traceback:
  K100 and K105 leave `KNOWN_ISSUES.md`.** `rewritten_numbers`, which parses a settings file a
  second time to keep the text of each number, turns a `RecursionError` of that parse into "… is
  JSON nested too deep for the parser", naming the file, as `json_object` does for the first
  parse. On Python 3.11 a settings object nested 990 or 991 deep passed the first parse and
  stopped `harness install` with a traceback and exit 1, in Claude Code's settings merge, in the
  Antigravity `merge_settings` and in `merge_grants` of the app's `config.json`; all three now
  exit 2 before anything is written. A new case of the Claude adapter and one of `merge_grants`
  make that parse raise `RecursionError` at any depth, so they hold on each Python.

- **The dotfiles kit's test of a review cut short no longer depends on GNU `cat`.** In
  `examples/dotfiles/tests/update-check.py`, the chezmoi stub's large `diff` ran `exec cat`, and
  the test relied on that `cat` dying of SIGPIPE, with 141, when the pager quits early, as the real
  chezmoi does. Ubuntu 26.04 ships the `cat` of uutils, which ignores SIGPIPE, so the `dotfiles` job
  failed the 8 `chezmoi diff` cases of section 16 on `ubuntu-latest` once it moved to that image.
  The stub now writes through a Python writer that restores the default SIGPIPE action, which dies
  of SIGPIPE on any system. The kit itself is unchanged: chezmoi, a Go program, dies of SIGPIPE on a
  broken standard output. The `dotfiles` job gains a step that prints the runner's `cat --version`
  and the exit status of `cat` on a broken pipe.

- **`harness install` allows `gh`, `git`, `glab` and `ps` in Antigravity, as Claude Code runs
  them outside its sandbox.** The first word of each command of `sandbox.excludedCommands` in the
  settings template becomes a `command(<word>)` rule at the end of the `allow` list, after the
  Kaimon rules, once: `command(gh)`, `command(git)` and `command(glab)` are new, and
  `command(ps)` was already there from `Bash(ps *)`. The CLI's `settings.json` and the app's
  `config.json` get them, and a grant that the user already holds is not added again. Without
  them the app asked before each `git`, `gh` and `glab` command. No `unsandboxed(…)` rule is
  written. The guard hook applies the template's Bash denies and asks before the app's rules, so
  `git push --force origin x` and `git add -A` are still refused and `gh pr merge 1` still asks;
  the probe checks the three. The setup pages and the adapter page name the four rules.

- **`harness install` writes the permission rules into the Antigravity app's grants, and grants
  each Kaimon tool on its own.** Each Kaimon tool of the settings template,
  `mcp__kaimon__<tool>`, becomes the rule `mcp(kaimon/<tool>)` in its list, `allow`, `deny` or
  `ask` (27, 7 and 5 tools), after the other rules of the list; the wildcard
  `mcp(kaimon/*)` is no longer written, because the app asked for each Kaimon tool even with it
  set. The CLI's `settings.json` gets these rules in its `permissions`. The desktop app reads no
  rule from that file, and keeps its grants in `~/.gemini/config/config.json`, so the install now
  merges the same rules, the command, path and host rules and the Kaimon rules, into
  `userSettings.globalPermissionGrants` there: each rule once, after the entries of its list.
  Every other key and every grant of the user stays in its place, the install removes no entry,
  a missing file is created, and the file it replaces is backed up. A file that is not a regular
  file or not a JSON object, a `userSettings` or `globalPermissionGrants` that is not an object,
  or an `allow`, `deny` or `ask` that is not a list exits 2 before any write. The app's grants per
  project, in `config/projects/`, are not touched. The guard hook refuses a write to
  `config.json` by a tool that writes a file, so an agent cannot widen its own grants with one; a
  command or a `multi_replace_file_content` call that writes the file gets `ask` from the guard
  (K103).
  The setup pages and the adapter page say that the install writes the app's grants, and the
  delta states that in the app a subagent's call that needs a grant shows the app's dialog, where
  it said that a subagent shows no prompt; the agents' rule that the caller opens the pull request
  no longer gives that as its reason.

- **The documentation names Antigravity as the fourth frontend.** The README, the home page, the
  introduction, the architecture, the dependencies, the command page and the component pages count
  four frontends where they counted three, and list Antigravity where they listed Claude Code,
  OpenCode and oh-my-pi. The table of the neutral vocabulary in `architecture.md` gains an
  Antigravity column: the `[antigravity]` table for `model:`, the tool names of `TOOLS`, and
  `inheritMcp: true` with `call_mcp_tool` for a Kaimon tool; the text states that a tier is the
  only model an Antigravity agent can name. `components/adapters.md` describes the Antigravity
  group in the form of the other adapters: `adapter.py` with the files it writes and its exits,
  then `guard.py`, `ANTIGRAVITY-DELTA.md` with its facts, and `UNDER-ANTIGRAVITY.md`. The setup
  pages for macOS and Linux gain the install of the app, the step that adds `[antigravity]` to an
  older `models.toml`, and the app's permission settings, each with its check: the app keeps its
  grants under **General → Tool Permissions**, which writes them to `~/.gemini/config/config.json`;
  no wildcard grant for Kaimon works there; a workspace below `~/Research` asks once for read
  access to each parent `CLAUDE.md`. The tier step
  has the user select "Gemini 4 Argon (Medium)" in the app's model menu, which an agent of tier
  `large` inherits, and the Kaimon check starts `julia-critic`. The Kaimon token step names
  Antigravity, whose `mcp_config.json` holds the token itself. The pages on rules, Kaimon, the tree
  instructions and `frontends.py` name Antigravity beside OpenCode and oh-my-pi.

- **`harness install` writes the agents and Kaimon for Antigravity.** `models.toml` gains a table
  `[antigravity]`, beside `[claude]`, which maps the tiers `large`, `medium` and `small` to
  Antigravity's tiers `inherit` (the session model), `flash`, `flash_lite` or `pro`, with an
  optional `[antigravity.model_overrides]` of agent to tier; `examples/models.toml` holds
  `inherit`, `flash` and `flash_lite`. Once `~/.gemini/` exists, a missing table or tier, another
  key, another value, or an override of no agent of `agents/` exits 2 before any write, naming the
  table and the key. The table is read on its own, and the plans of OpenCode and oh-my-pi stay as
  they are. Each agent of `agents/` goes to `~/.gemini/config/agents/<name>.md` with `name`,
  `description`, its tier's `model`, its tools in the family of a subagent's default set
  (`view_file`, `list_dir`, `replace_file_content`, `write_to_file`, `grep_search`,
  `find_by_name`, `run_command`, `invoke_subagent`, `search_web`, `read_url_content`; `[]` for an
  agent with none), `subagent: true`, and `inheritMcp: true` for an agent with a Kaimon tool; no
  effort and no isolation. An "Under Antigravity" section from the new
  `adapters/antigravity/UNDER-ANTIGRAVITY.md` replaces each Claude Code mechanism that the agent
  uses: a preloaded skill, worktree isolation, the `Agent` tool, a background run, a Kaimon tool,
  the pull request. A council gives one warning for each agent that it names, and no seat file.
  `~/.gemini/config/mcp_config.json` gains the server `kaimon`, with the token of
  `~/.config/kaimon/opencode-token` written out, mode 600 and no backup, and the dry run never
  prints it; every other server and key of the file stays as it is, an empty file holds none, and
  a file that is not a JSON object, whose `mcpServers` is not one, or that holds a key twice in
  one object outside its Kaimon entry exits 2 before any write. With no token, the file is
  neither read nor written, and one warning says so. The guard hook refuses a write to the
  installed agents. A file of `config/agents/` with no source is listed as EXTRA. The delta
  states the agents' tiers and that round 1 of `build-part` runs two critics on the session
  model.

- **`harness install` writes Antigravity's instructions, rules and skills**, below
  `~/.gemini/config/`. The global instruction file `GEMINI.md` is the new
  `adapters/antigravity/ANTIGRAVITY-DELTA.md`: the sandbox and the guard hook as the controls, no
  RTK rewrite, a worktree made with `git worktree add` in `~/Research/.worktrees/`,
  `invoke_subagent` for the `Agent` tool, no effort per agent, each scoped `CLAUDE.md` read by the
  model itself, and the path rules with their scopes. `RTK.md`, the core and the tree
  instructions are each a rule of `rules/` with `trigger: always_on`. Each rule that Claude Code
  installs goes to `rules/` too, its `paths` as `trigger: glob` and `globs`, and a rule with no
  `paths` as `trigger: always_on`; Antigravity does not load a global glob rule, so the model
  reads the rule that the delta names. Each skill goes to `skills/<name>/` with its own files and
  their modes, its `SKILL.md` without `model:`. Every Markdown file but `GEMINI.md` names
  `~/.gemini/config/` where it named a copied path below `~/.claude/`: `RTK.md` and the files of
  `instructions/` in `rules/`, where the always-on files are, and `hooks/`, `rules/` and
  `skills/` at the same path. The install exits 2 before any write when an instruction file or a
  rule holds an include, `@[label](path)`, whose expanded size it cannot measure, or has 24,000
  bytes or more, the size at which Antigravity cuts it, or when together they have 80,000 bytes or
  more, Antigravity's 20,000-token rules budget at 4 bytes a token; and when two sources give one
  rule path. A rule or a `SKILL.md` with CRLF line ends gets the frontmatter keys of one with LF
  ends. A file below `config/rules/`, `config/skills/` or `config/hooks/` with no source is listed
  as EXTRA with its removal command. The guard hook refuses a write to these copies as the
  settings template refuses one to Claude Code's: `guard-paths.json` adds the copy of each Edit
  deny and ask of the template on `~/.claude/RTK.md`, `instructions/`, `hooks/`, `rules/` or
  `skills/`, and Edit denies for the global instruction files that Antigravity loads,
  `~/.gemini/config/GEMINI.md`, `~/.gemini/config/AGENTS.md` and `~/.gemini/GEMINI.md`; a read
  of them passes. `hooks.json` gains a `SessionStart` handler that runs a copy of
  `install-drift.py` and gives its warning as an `injectSteps` system message, `{}` when the
  install is current, and a warning that names the copy when it exits with an error or its
  output is not a JSON object with a text `systemMessage`; `hooks/probe.py` checks that it gives
  the verdict and the text of `install-drift.py` on each drift case, and a warning on each such
  failure.

- **`harness install` writes the permission layer of Antigravity**, below `~/.gemini/`, once
  Antigravity has made that directory; without it the plan holds no file and one warning. The new
  adapter `adapters/antigravity/` writes `config/hooks.json`, one hook that runs
  `config/hooks/guard.py` by its absolute path on every tool call, the seven guard scripts beside
  it, `config/guard-paths.json`, and three keys of the CLI's `antigravity-cli/settings.json`:
  `permissions`, `toolPermission: "proceed-in-sandbox"` and `enableTerminalSandbox: true`. The
  merge keeps every other key and the file's indent, and backs up the file it replaces; a file that
  is not a regular file or not a JSON object exits 2 before any write. `guard.py` gives the guard
  scripts Claude Code's payload, from the `CommandLine` and the resolved `Cwd` or first workspace
  path of a shell call and the `Arguments` of a Kaimon `ex` or `manage_repl` call. It refuses a
  path of the `deny` list in any path argument or any word of a command; that list adds
  `~/.gemini/config/mcp_config.json` and the files of the layer itself. As OpenCode's guard does,
  it also refuses a directory that holds such a path when a word globs into it, the command
  recurses or `cd`s into it, or it is the call's `Cwd` or `SearchPath`. On a shell call it applies
  the template's Bash denies and asks to each segment of the command, the bodies of `$(…)`,
  backticks and `( … )` included, on the words of the segment from any word, so that the desktop
  app, which reads no `permissions`, still refuses `git push --force`, also after `FOO=1`, `env`
  or `then`. On a tool that writes a file, it also refuses a path of the `edit` list, every Edit
  deny of the template, and asks for a path of the `ask` list, every Edit ask. A pass answers
  `ask`, which leaves Antigravity's own rules in force, and any failure of a guard answers `deny`.
  The rules are the settings template's: each Bash entry a `command(…)` rule, whose `*` in an
  allow rule matches no text across a segment, each Read and Edit path a `read_file(…)` or
  `write_file(…)` rule, each allow host a `read_url(…)` rule, a `read_file(…)` deny for
  `mcp_config.json`, and `write_file(…)` denies for it and the files of the layer. A path with a
  glob that Antigravity cannot express is dropped from the rules, and `guard.py` still covers it:
  the seven `Read(**/X)` denies in its `deny` list, seven Edit denies and two Edit asks in its
  `edit` and `ask` lists.
  `hooks/probe.py` runs `guard.py` on a fixture home, with cases for its refusals and for each way
  in which it fails closed.

- **`verify-workflows.jl` knows the majors of `docker/setup-buildx-action` (v4),
  `docker/login-action` (v4) and `docker/build-push-action` (v7).** A package with an extra
  workflow that builds a Docker image made the check report those actions as unknown and fail,
  so `harness ci-protection` refused to run.

- **`pre-push` passes `--check-bounds=auto` to the test process through `Pkg.test`'s
  `julia_args`.** Up to Julia 1.12, `Pkg.test` gives the test process `--check-bounds=yes` whatever
  the calling process uses, so on a 1.12 default the hook ran the suite with `yes` and recompiled
  every dependency into a separate cache. A probe package reports `check_bounds` 1 in its test
  process on 1.12 without the keyword and 0 with it; on 1.13 it reports 0 either way.

- **A spec check that needs a device is tagged `(device: metal)`, and runs from a Kaimon session.**
  The Bash sandbox has no GPU, so a Metal premise failed there and `spec-gate.py` reported the spec
  `INVALID`. `spec-validate.py` runs a tagged command only with `--devices metal`; elsewhere it
  prints `not run (needs metal)` and ends `UNMEASURED` with exit status 2, never a pass.
  `spec-gate.py` passes `--devices` through and prints `UNMEASURED <devices>`. `spec-format.md`
  gives the Kaimon route, a detached run that writes a log, and `build-part` and `build-reviewed`
  rerun an unmeasured gate that way.

- **`spec-validate.py`'s rule 10 refuses a `git grep` without `-P` that uses `\b`, `\s`, `\w` or
  `\d`**, in a command or in a file of the spec's `checks/`. Apple Git ignores those escapes, so
  the pattern matches nothing and an absence check cannot fail; the first draft of a converted spec
  had three such checks. `spec-format.md` also requires each absence grep to find its target on
  the base as a premise.

- **A new plan specifies each part in the spec-delta format.** `plan-parts` writes the spec of a
  part of tier `build` or `reviewed` as a file, `Tasks/Evidence/<plan>/<part>/spec.md` with its
  `checks/`, after `skills/plan-parts/spec-format.md`: a living spec whose premises run on the
  base, a change proposal, a delta of requirements with WHEN/THEN scenarios, a `check:` and a
  `catches:` each, and the mutant table. Two rules come from the P38b pilot: a premise for each
  API convention a clause depends on, and a `domain:` for each scenario that enforces a reference.
  The premise check marks a convention with no premise. The part's cell is `spec, §V, §L`. A plan
  whose parts have spec sections keeps them.

- **`scripts/spec-validate.py` is the strict validator of such a spec**, ported from the pilot's
  `validate.py`: headings, not substrings, nine rules, and the premises run on the base commit,
  which `--repo` exports with `git archive`. `spec-gate.py` runs it in place of its label test for
  a part whose cell names `spec`, and prints `INVALID` or `MISSING spec`; `build-part` and
  `build-reviewed` start no invalid part. `spec-bundle.py` copies the spec into the bundle whole
  and names `$SPEC`, and `evidence.md` says how a builder and a critic read it.

- **The gate of a spec-delta part runs the spec's checks and CI in every round** (B5).
  `julia-test-runner` runs `spec-validate.py --head` on the worktree after the suite, which fails a
  check that writes into the head; the dispatcher pushes the branch and reads every CI job. A
  failed check or job blocks the round. The pilot's gate found a broken commit order and a Windows
  path bug that no critic had judged.

- **The pull-request body lists every decision taken without the user** (B9): each advisor and
  arbitrator line and each clause the head does not meet as the spec writes it, under
  `## Decisions taken without the user`, in `julia-builder` and `part-builder`. Before, only the
  advisor's lines were listed.

- **The settings template allows the four read-only Zotero tools** `mcp__zotero__ping`,
  `search_items`, `get_item` and `list_attachments`. Before, they were allowed only in a
  `settings.local.json`, which `harness settings` does not measure and the installer warns about.

- **`latex-revision` allows for a shared preamble that already defines the marking block.** A
  document that inputs one adds only the dated comment of its pass and any new colour; defining
  the block a second time stops LaTeX with `Command \fixed already defined`.

- **Julia jobs over shared packages run together when their `CacheFlags` match.** The concurrency
  rule of `julia-test-runner`, `build-part`, `julia-package-audit` and `julia-load-doctor` states
  the condition, not a ban: on Julia 1.13 with no `--check-bounds` set, `Pkg.test()` and
  `run-tests.jl` pass the session's own setting, so a suite and another job are safe together; up
  to 1.12, or in a session started with a `--check-bounds` flag, they are not. `julia-test-runner`
  gives the cases as a table and keeps the advice to suspect a concurrent job before the code on a
  `CacheFlags` or extension `MethodError` failure. `build-part` lets two parts run their suites
  together on 1.13. Before, each file forbade a suite beside any other heavy Julia job over shared
  packages, which ruled out safe parallel builds.

- **A builder and a critic read one spec bundle per part, not line ranges of the task file.** The
  new `scripts/spec-bundle.py` writes the part's rows, the sections its `sections` cell names, §V,
  §L and the sections that §L's lines *The builder also reads* and *The critic also reads* name
  (`§6`, `*Traps*`, the preamble of a section) into one file, with a hash and the line range of
  each section; a name that matches nothing is printed as `unresolved` and exits 1. The
  `build-part` skill writes it before every spawn of a builder or a critic and passes its path, so
  a decision written into the task file reaches the next spawn; an unresolved name holds the part
  back. `julia-builder` and `julia-critic` read the bundle whole and nothing else of the task file,
  and name its hash in their reports. `plan-parts` writes each part's bundle before a plan is done
  and treats an unresolved name, or a needed section that the bundle lacks, as a defect of the
  plan; its §L template names sections by key or heading. Before, a builder read the sections of
  its cell and found the rest by `grep -n`: most builders and fixers of six measured builds skipped
  the *Traps* or the working rules that §L named only for the critic, and a fixer often read a
  pointer to one decision and nothing else. The bundle leaves out the narration of the state cell
  and any handover filed below §L. `part-builder`, `part-critic`, `advisor` and `arbitrator` still
  read the task file by line range.

- **The landing page, the README and the Introduction list the same six features, in the same
  order.** The features are: one configuration for three frontends, private data across
  machines, the sandbox and safety in layers, a directory tree for research work, research memory,
  and agentic software engineering. Each tile of the landing page links its page. The tiles
  *Instructions that load when they apply*, *Long work goes to a sub-agent* and *Ideas for any
  language* are gone; a line below the tiles says that most ideas apply to any language. The
  hero tagline names the configuration, the safety settings and the working environment. The
  README keeps one more feature, the tools for Julia packages and papers, and names
  `harness doctor` under the first one. In the Introduction, *What a harness adds* becomes *What
  the harness does*, with the six features. The overview figure is now *The research tree, the
  components and the frontends*, so that "layers" names only the three layers of an install and
  the layers of control. The glossary gains *Research tree*, and each newcomer page links its
  first use.

- **The documentation site has a page for each main feature of the harness.** Three pages are new:
  *The research tree* (`research-tree.md`, under *Use*) replaces *An example tree*. It says why
  the work is one tree, gives the example layout in one table, says how to adapt it, and names the
  places of the worktrees and of `.scratch/`. It also states that the settings template and the
  guard hooks name `~/Research` itself, whatever `$RESEARCH_ROOT` says. The section on the
  subcommands for the whole tree moves to it from *Typical use*. *Private data across machines*
  (`private-data.md`) says what is private, how `harness leaks` and gitleaks keep it out of the
  repository, and how the dotfiles kit, `claude-autocommit` and git carry it to each machine.
  *Research memory* (`memory.md`) lists the kinds of memory, with who writes each one and when a
  session reads it, says where a fact belongs, and names the checks that keep the memory correct;
  it is marked as in development. *Agents at work* becomes *Agentic software engineering*
  (`agentic-engineering.md`). It gains sections on sub-agents, on the path from a plan to a pull
  request, on worktrees, on pull requests and on models, and its call graphs are under *Who spawns
  whom*. The sidebar lists *Use* as Typical use, The research tree, the two commands and the
  profile, and *Background* in the order of the features: architecture, private data, security,
  memory and agentic software engineering. `check-site.mjs`, `newcomer.mjs` and the docs check of
  `harness test` follow the new file names; the code-span check of the research-tree page accepts
  the path `docs/make.jl`.

- **`dotfiles-merge` and `dotfiles-update` of the dotfiles kit say why they stop when you quit
  the review early.** A pager that quits before the log, the diff or `chezmoi diff` is written to
  its end made git exit 141 and `set -e` end the script with no message, and made `chezmoi diff`
  hang. Each part of the review now goes through git's pager in a pipe of the script's own. A
  broken pipe prints one line on standard error, such as `dotfiles-merge: you quit the review
  early; nothing is merged. Run dotfiles merge <branch> again and read the review to its end.`,
  and exits 1. After the merge is pushed, or in `dotfiles-update`, the line says that nothing is
  applied, and names `chezmoi diff` and then `chezmoi apply`. Any other failure stops the script
  with its own status. Clause 16 of `tests/update-check.py` covers the stops, a pager that reads
  to the end, and two mutants; the manual page gains the section *The review*.

- **The documentation site gains the manual page of the dotfiles kit, `dotfiles-command.md`.** It
  gives the synopsis, the exit status, the files and where to run each of `dotfiles update`,
  `dotfiles check [--full]` and `dotfiles merge <number | branch>`; the update path and its trust
  model, in which a machine applies only commits signed by a key of its applied `allowed_signers`;
  the steps of a new machine and of the first signed commit; the data keys of
  `.chezmoidata/machines.toml`; and how to start a private copy with `harness dotfiles-kit`. The
  page is in the sidebar, under *Use*, and in the menu of the site check. The two setup pages
  gain a section *Dotfiles (optional)* that links it, the CI section of `development.md` names the
  job `dotfiles`, the `examples/` row of `architecture.md` names the kit, and the sections of
  `harness dotfiles-kit` link the page. The edge catalogue of `build-part` gains two edges of a
  tool that reads files or a tree: a refusal of a directory compared by path, and a write to a
  path that holds a FIFO or a file that cannot be read.

- **`harness dotfiles-kit [--apply] DEST` copies the dotfiles kit into a chezmoi source.** It
  reads `examples/dotfiles/kit.toml` and lists each code file of `DEST` that is missing or
  differs from the kit in its bytes or its execute bit, and each seed file that `DEST` lacks; the
  dry run exits 1 when it lists one. `--apply` copies them and never writes a seed file that
  exists; a file that `kit.toml` does not name stays as it is. It refuses, with exit 2, a `DEST`
  that is not a directory, and the applied source `~/.local/share/chezmoi` or a directory below
  it, by device and inode, so a link, `..`, a case variant or a firmlink of it is refused too: the
  copy goes into a clone, on a branch, and through a merge request. A `kit.toml` entry whose file
  the harness lacks exits 2 with one line that names it, and so does a file whose directory
  resolves outside `DEST` through a symbolic link, before the first write, and a code file that
  cannot be read. A link at a code file's own path is replaced; `--apply` exits 2 on anything
  else there that is not a regular file, such as a directory or a FIFO. The contract sweep gains
  the argument `{kit}`, an empty fixture directory, and runs the dry run on it.

- **The dotfiles kit gains its setup scripts and the files of `~/.config/research-harness/`.**
  `examples/dotfiles/.chezmoiscripts/` holds the five scripts that set up a machine: the tool
  check, the clones, Julia, the harness at its pin, and the services. The seeds are
  `.chezmoidata/julia.toml`, the Julia packages of every host, and the five files of
  `dot_config/research-harness/`, with the placeholder values of `examples/profile.toml`,
  `models.toml`, `network.toml`, `providers.toml` and `repositories.toml`. The profile keeps two
  template actions: the home directory, and `autocommit_branch` `memory/<host>` on every host but
  the template host. The clone script reads its four remotes, the harness's among them, from a
  new `[remotes]` table of `.chezmoidata/machines.toml`, which also gains a placeholder Linux
  host, `example-linux`. The services script loads the three jobs of the harness and no personal
  job. Two new tests come with the scripts: `render-check.py` renders the kit for each host,
  checks the kit's targets only and allows any other target, and `script-check.py` runs each
  script in scratch homes with stub programs. When the kit is `examples/dotfiles/` of a harness
  checkout, `script-check.py` renders the services with that checkout at its HEAD; otherwise it
  uses `~/Research/Harness` at `harness_commit`. Both run in the CI job `dotfiles` and in the
  pre-push hook beside the three tests of the update path.

- **The dotfiles kit, `examples/dotfiles/`, starts with its update path.** The scripts that keep
  a chezmoi source signed and applied lived only in a private dotfiles repository, with its
  private values written into them. The kit ships them as a chezmoi source with placeholder data:
  the driver `dotfiles`, `dotfiles-update`, `dotfiles-merge` and `dotfiles-check`, the templates
  that they share, the signing settings of git as `.chezmoitemplates/gitconfig-signing`, and the
  seeds `.chezmoidata/machines.toml`, `dot_config/git/allowed_signers` and
  `.chezmoitemplates/chezmoiignore.local`, which `.chezmoiignore` includes at its end.
  `examples/dotfiles/kit.toml` names each file as code, which a copy keeps byte-identical, or
  seed, which a copy owns once it has it. Three changes come with the move. `dotfiles-merge` signs
  with the `signing_key` of the host data, sets `SSH_SK_PROVIDER` only from a non-empty
  `sk_provider`, and stops before the fetch when the host has no `signing_key`. `dotfiles-check`
  prints a `kit` line: WARN that names each code file of `kit.toml` that differs from the harness
  at `harness_commit` or that the source lacks, WARN when that `kit.toml` has no code line in the
  form `"<path>" = "code"`, and SKIP when that commit has no kit or the harness checkout lacks it.
  `dotfiles merge <number>` asks `gh` for an origin on github.com and `glab` for any other host,
  as `harness repos status` reads the origin, and stops with "not found" when that program cannot
  read it. The tests `update-check.py`, `check-check.py` and `driver-check.py` run in a new CI job
  `dotfiles`, with chezmoi 2.73.2 from its release tarball, checked by its SHA256, and in the
  pre-push hook on a push to `main` when `chezmoi` is on the `PATH`.

- **`harness clone`, `harness repos` and `harness update`.** A second machine had no way to clone
  the research tree, no command pulled every repository, and no command showed which
  repositories were ahead, behind or had open pull requests. `harness clone [SELECTION ...]`
  clones each repository of a new repository table, `repositories.toml` beside the profile
  (`examples/repositories.toml` shows the form), and refuses the whole run when a directory is in
  the way. `harness repos status` fetches every repository in parallel and prints its branch, its
  commits ahead and behind, its changed files and its open pull requests, from `gh` or `glab`,
  and names each drift from the table. `harness repos pull` fast-forwards, `harness repos push`
  pushes one repository at a time, and `harness repos sync` does both. A selection such as
  `papers` or `knowledge` limits each to one group or one fixed repository. `harness update`
  brings the harness checkout on `main` up to `origin/main`: it shows the diff, asks, merges
  `--ff-only` and runs `harness install --apply`, and it does not move a pinned checkout at a
  detached HEAD. **`harness push-all` is now `harness repos push`**: the flag `--skip-hooks` is
  `--no-verify`, with the old name as an alias. The push now fetches first, so it sees a commit
  behind on the remote; it no longer prints the one-off hint to run `ci-protection`.

- **`harness-command.md` is a manual page.** It gave one table row per subcommand and left the
  options, the exit status and the place to run each subcommand to `--help` and other pages. It
  now has a synopsis, the global options, a section for each subcommand with its options, exit
  status, files, where to run it and examples, and tables of the environment variables, the files
  and the exit status.

- **"Subcommand" in place of "verb".** The docs, the help, the docstrings, the code and the
  `build-part` skill called `install`, `doctor` and the others the verbs of `harness`.
  "Subcommand" is the term that a reader of a command-line tool knows, and "command" has three
  meanings here already: a shell command, a slash command and the `harness` command itself. The
  usage line of `harness --help` now reads `<subcommand>`, and the heading *The subcommands for
  the whole research tree* of `daily-use.md` replaces *The verbs for the whole research tree*.
  In the code, `args.verb` is `args.subcommand`, and `VERBS` and `settings_verbs` of the contract
  sweep are `SUBCOMMANDS` and `settings_subcommands`. A name that means a grammatical verb, such
  as the word "wrote" in `githooks.py`, keeps `verb`.

- **The docs, the README and the docstrings use one set of standard terms, and every verb has
  its help.** A review of the language found word-for-word phrases where a standard term exists
  ("the installer of Claude Code", "the user manager of systemd", "start file"), long sentences
  with a file or a condition as the subject of "exits 2", internal words used before any
  definition (dispatcher, council, verify round, §V and §L), and terms with several meanings.
  The pages now say "shell startup file", "the systemd user manager", "lingering", "the Claude
  Code sandbox", "working tree", "sub-agent", "diff", "private strings" and "the template host",
  define the internal words at first use, and split the long sentences. `harness-command.md`
  defines a verb as a subcommand of `harness`. The docstrings lose the private paths, the dated
  incidents, the round numbers and the benchmark labels, and keep each mechanism. Eight
  docstrings and help strings that were false against the code are corrected; among them the
  `--apply` help of `skill-triggers`, which runs paid `claude -p` sessions, and the `format` help,
  which skips some directories. `harness <verb> --help` now prints a description for every verb
  and every `settings` sub-verb, and every option and argument has help. K73 lists four files
  in place of six.

- **The README describes the harness and links the setup pages.** Its short *Installation* left
  out the frontends, Kaimon and the jobs, so a reader who followed it had no frontend for the
  next section, and it drifted from the setup pages. Its *A first session* repeated the first
  steps of the tutorial. Both sections are gone. *Features* now also names the builder-critic
  loop, the tools for Julia packages and for papers, one profile for every machine and
  `harness doctor`; *Getting started* links the two setup pages, the tutorial and the
  introduction. The README, the setup pages, the tutorial and the introduction call the entries
  of the glossary terms, not words.

- **The output of `harness install` and of the Julia test files is in columns.** The install
  padded each label to 34 characters, so a longer label pushed its status out of the column. The
  label column now has the width of the longest label of the install, and two spaces separate it
  from the status. `gate-test.jl`, `mutants-test.jl`, `run-tests-test.jl` and
  `test-layout-test.jl` printed one summary table per top-level test set, each with its own
  widths. Run as a script, each file now runs its test sets inside one verbose test set and prints
  one table. A failure no longer stops the file at the end of its test set: the other test sets
  run, and the file exits non-zero at the end.

- **The two setup pages have the same steps in the same order, and the docs match the code
  again.** *Setup on macOS* gained the steps that only *Setup on Linux* had: *Check the machine*,
  the frontends (Claude Code by its installer, OpenCode 2 and oh-my-pi by their Homebrew taps),
  the Seatbelt sandbox, Kaimon, the launch agents with `launchctl bootstrap`, and the Kaimon
  token. It no longer makes `~/.claude/skills`, which the install does not need; the README's
  short form dropped it too and names `template_host`. Each page holds its own text for the
  install's three frontend sections, the providers and the network overlay. `harness doctor`
  names `setup-macos.md` for each `FAIL` on macOS. *Adapting the profile* opens with a table of
  the four files in `~/.config/research-harness/`, and says that `launchd_prefix` is for macOS
  only, that `protected_dir` is relative to `home` and that the `leak` item `~` is the home path.
  `/review-pr` waits for the CI runs that `julia-pr-shepherd` names, since the agent does not
  wait. Corrected stale statements: the frontmatter keys (eleven), the five shell guards of
  oh-my-pi, the settings keys that the install adds, the users of `parts-table.awk`, the tutorial's
  dry run, the branch push of the pre-push hook, the counts of the Julia test files and the
  applied verbs, the new builder per round of `build-reviewed`, `ci-protection` and `format` among
  the tree verbs, and the layout table of *Architecture*.

- **`harness doctor` checks a machine's setup in one command.** The checks of the setup pages ran
  one by one, by hand, on each machine. The new read-only verb prints one line per check, `PASS`,
  `WARN`, `FAIL` or `SKIP` with a detail, and a `FAIL` line names the section that fixes it: the
  system and, on Linux, the user-namespace settings, the `bwrap` sandbox and `socat`; each tool of
  `docs/src/dependencies.md` against its minimum, which a case compares with the page, and the Julia
  packages of the scripts' environment; the profile, the `tree_agents` and OpenCode directories,
  and `autocommit_branch`; the dry run of `harness install` and each of its warnings; Kaimon, its
  jobs under `systemd --user` or launchd, linger, `~/.claude` as a repository with an `origin`
  when the autocommit job is enabled, and the Kaimon token by its mode and size only. `--full`
  adds `harness test` and `julia -e 'using Revise'`. It exits 1 when a check fails, else 0. In a
  session's sandbox, a command or a file that the sandbox refuses gives `SKIP`, so the verb runs
  in a plain terminal for its real verdict. *The check that it worked* of both setup pages ends
  with it.

- **One profile for every machine, and the findings of a test of *Setup on Linux*.** The
  profile needed one edit per machine: `autocommit_branch` is `main` on the machine whose memory
  is the template and a branch of its own on each other. A new optional key, `template_host`,
  names the template machine by its short host name (up to the first `.`, as `hostname -s`
  prints it). Without `autocommit_branch`, every verb now reads `main` without `template_host` or
  on that machine, and `memory/<short host name>` on every other; a given `autocommit_branch`
  still wins, and `harness get autocommit_branch` prints the value. A `template_host` that is
  empty, holds a `.` or is not a string exits 2. `examples/profile.toml` sets `template_host` and
  no `autocommit_branch`, and `harness leaks` renders it under the host name `example-other`. Both
  setup pages say to write the profile once and copy it to each machine. *Setup on Linux* names
  `~/.bashrc` and `~/.zshrc` for each `export` line, says that the juliaup installer stops over an
  earlier juliaup, gives the `.env` lines of oh-my-pi as a command with a check, adds *The Kaimon
  token* (the first key of Kaimon's `config.json` into `~/.config/kaimon/opencode-token`), checks
  that `~/.claude` is the top of its own git repository before it enables the autocommit timer,
  gives the administrator's linger command with the account name in a line of its own, and shows
  the login of Claude Code with `claude setup-token` and `CLAUDE_CODE_OAUTH_TOKEN` read from a
  file under `~/.config/api-keys/`. *Setup on macOS* names both start files too.

- **The profile takes `~`, and `home` is optional.** `examples/profile.toml` held the home path
  `/home/example` in five keys, and a reader had to replace every occurrence. `harness` now reads
  the profile with `home` set to the home directory of the user who runs it when the profile names
  none; a given `home` must be an absolute path without `~`, else the verb exits 2 and names the
  key, and a trailing slash is removed. A string value that is `~` or starts with `~/`, at the top
  level or as an item of a list, becomes `home` or `home` with the rest; any other `~` stays.
  `get`, `render`, `install`, `leaks` and the other verbs read these values. The example writes
  `harness`, `tree_agents`, `repository_roots` and the home entry of `leak` with `~`, has `home`
  as a comment, and works as copied: CI's `systemd-analyze verify` job renders the units with it
  unchanged, and the contract sweep copies it unchanged. `harness leaks` renders the templates
  with the example under the home `/home/example`, so that the running user's home in `leak`
  matches no rendered path. The comment of `memory_project` and its row in `profile.md` say that
  the value is a label, not a path, and that it must be the same on every machine that shares one
  memory pool. The profile sections of *Setup on macOS* and *Setup on Linux* no longer ask the
  reader to replace the example path.

- **Setup on Linux installs the frontends and covers `aarch64`.** The page gave no command for
  Claude Code, OpenCode or oh-my-pi, nor for RTK, jq or Kaimon, its release file names were for
  `x86_64` only, and its juliaup line asked questions. It now starts with *Check the machine*,
  which changes nothing and prints the system, the architecture, the two `sysctl` keys of user
  namespaces, the login shell, the user manager of systemd, the groups that show an administrator,
  what an earlier install left, the `apt-get` candidates and the Secret Service. *The
  dependencies* adds jq to the `apt-get` line, sets the gitleaks and RTK file names in one
  `case "$(uname -m)"` block for `x86_64` and `aarch64` (another value prints a message and
  downloads nothing), installs RTK 1.0.1 after the `sha256sum -c` of its `checksums.txt`, runs the
  juliaup installer with `--yes`, and checks the version of each tool. A new section, *The
  frontends*, installs Claude Code, OpenCode 2 (`opencode.ai/v2/install`; the installer without
  `v2` installs OpenCode 1 only) and oh-my-pi (with `--binary`, so that `omp` goes into
  `~/.local/bin`), each with its directory, its update command, its `PATH` line and a version
  check, and an optional check of Claude Code against its signed manifest. A new *Kaimon* step
  installs Kaimon with `Pkg.Apps.add`, and *The jobs* refers to it. *`harness install --apply`*
  makes the two directories that the install needs, the tree instructions and the OpenCode
  configuration; it no longer makes `~/.claude/skills`, which the install makes itself.

- **A new guard hook, `git-archive-output.py`, refuses `git archive -o` and names the read that
  needs no prompt.** Agents wrote an archive of a commit to read its unmodified tree, usually the
  base of their branch: the permission log holds 35 such prompts from 2026-10-04 to 2026-10-19,
  from critics, builders, shepherds, reviewers and main sessions. `-o` writes outside the sandbox,
  so the `ask` rules on it prompted for what is a read. The hook exits 2, and its message gives
  `scripts/base-tree.jl` for the tree or some paths of it, `git show` for one file and
  `git ls-tree` for the list of files; a tar file that is itself the result goes to the user. It
  reads the option in every spelling git takes, which no glob states: behind other short options
  (`-vo`), with the value attached (`-oout.tar`), as a prefix of `--output`, and after global
  options. Claude Code runs it on `PreToolUse`/`Bash`, and the guards of oh-my-pi and OpenCode run
  it on each shell call. It starts in about 18 ms, as `gh-api-writes.py` does. `hooks/probe.py`
  holds 29 cases for it. The `ask` rules stay for a call that reaches git another way.

- **`OMP-DELTA.md` says that a compound command and a `git -C` run without a prompt.** It said
  they cost a prompt. Under `yolo` only a `prompt` pattern asks; a probe in an interactive
  oh-my-pi session ran `git -C <repo> status` and `cd <repo> && git log` unasked, and
  `cd <repo> && gh pr create --help` asked.

- **The pre-push hook runs `harness leaks` on a push of a topic branch.** It gated a push to
  `main` only, and CI cannot run `harness leaks`, because the leak list is in the user's profile.
  So a changelog entry of #53 named a private repository, passed CI, merged on GitHub, and the
  next push of `main` was refused for a leak it did not add. A push of any ref other than `main`
  now gets `harness leaks --commits` over the tree at the pushed SHA and the commits that the
  push sends (remote..local, or the commits that `origin/main` lacks for a new branch), in a
  `git clone --shared` at that SHA, and a hit or a failure refuses the push with one line. A
  branch runs no gitleaks check and no suite; CI runs them. The path for `main` does not change.
  Three cases of `harness test` push a fixture branch: a clean branch passes, a branch whose new
  commit adds the leak string is refused although its next commit removes it, and a branch whose
  tree holds the string of an earlier commit is refused. `development.md` and `setup-macos.md`
  describe the branch check.

- **`glab auth status --hostname <host>` runs without a prompt, and the forms that print the
  token are refused.** Only the bare `glab auth status` was allowed, so a check of one GitLab
  instance asked. `glab auth status --show-token`, `-t` and `-at` print the token, so `deny`
  holds `glab auth status *--show-token*`, `*-t*` and `*-at*`; a host name that contains `-t`
  is refused too. The permission block of `opencode.jsonc` carries the three `deny` rules.

- **A clone under `.worktrees/` or `.scratch/` gets no trust command in the report.** The global
  `CLAUDE.md` told a session to give `harness trust --apply` after every clone under
  `~/Research`, and named only a worktree as an exception. `harness trust` skips `.worktrees/` and
  `.scratch/`, so for a temporary clone there the command adds no entry, and the report asked the
  user to trust a clone that was deleted after its merge. The rule now names both directories.

- **A fix round runs only the mutants that its fix touches.** Round 1 still runs the full set.
  On 2026-10-19 the second fix round of the oh-my-pi part M5 (the learning package) spent
  about 76 of its 103 minutes on mutant runs: its builder ran all 36 mutants of the earlier
  rounds again, in six lists of 20 or fewer, so each mutant ran cold, at about a minute each, with
  a smoke run per list; that one run took 37 minutes. The fix changed three test files and no source file, so none of the 36
  had a site in it. The new section *A fix round's mutants* of `skills/build-part/evidence.md`
  selects four kinds: an own mutant per guard, branch, comparison and decided edge of the fix;
  an earlier mutant whose `from` lies in a function that the fix changes; a named mutant whose
  test in *Tests catch* the fix changes or deletes a line of; and each survivor that the last
  critic names. Every other mutant keeps its earlier verdict, and the selected ones run in one
  list. `julia-builder` and `part-builder` follow it in a fix round, their *Mutants* table gives
  the kind of each selected earlier mutant and the count of kept verdicts, and `build-part` and
  `build-reviewed` name it in their check of the report. `mutate.jl` does not change. A case of
  `harness test` checks that the section holds its four rules and that the four files point at
  it.

- **The walk-throughs cite the lines that state their steps.** Each edge of a walk-through
  figure cites the `file:line` that states its step, and `harness test` checked only that the
  line exists. Ten edges of `walkthrough-build-part.toml`, all eight of
  `walkthrough-build-reviewed.toml` and two of `walkthrough-install.toml` cited a line that does
  not state the step, five of them a blank line. Each now cites its step, and `harness test`
  also refuses a citation of a blank line.

- **Agent shell commands run Julia with two threads and two BLAS threads.** A part runs up to
  three critics and a suite at the same time, and an unset `OPENBLAS_NUM_THREADS` gives each Julia
  process one BLAS thread per core. On 2026-10-19 two oh-my-pi parts that ran together held the
  load average at 160–240 for almost two hours, and the 3600 s job deadline killed a full suite
  run. The settings template's `env` now sets `JULIA_NUM_THREADS=2` and `OPENBLAS_NUM_THREADS=2`,
  and OpenCode's `plugins/env.ts` sets both. `harness install` now adds each variable of the
  template's `env` that `~/.claude/settings.json` lacks, and keeps a value that the file sets;
  before, it added a missing top-level key only, so a new variable never reached an existing
  file. oh-my-pi has no `env` setting, so the install warns, with the lines, until
  `~/.omp/agent/.env` or the environment sets each variable of the template's `env` but the
  `CLAUDE_CODE_*` ones. This also covers `JULIA_PKG_USE_CLI_GIT`, which oh-my-pi's shell commands
  did not get. A `-t` flag on a command still sets its Julia threads, and a script can still call
  `BLAS.set_num_threads`.

- **Setup on Linux gives all the steps.** Before, `docs/src/setup-linux.md` gave the dependencies
  only and said the other steps were coming. It now has the sections of `setup-macos.md`, each
  with what it does, why and its check, for Debian and Ubuntu, with the package names and versions
  checked on Ubuntu 26.04 only, and three sections of its own: the sandbox of Claude Code
  (bubblewrap and socat, with a `bwrap` check), the jobs (the `systemd --user` units and linger),
  and a machine reached over SSH. Its
  `apt-get` line no longer installs gitleaks, because Ubuntu 26.04 packages 8.16.0, below the
  minimum 8.21: gitleaks comes from its release into `~/.local/bin`, checked against the
  release's checksum file, and only a push to the harness needs it. The page is a newcomer page
  of `docs/scripts/newcomer.mjs`. `dependencies.md` names bubblewrap and socat for the sandbox on
  Linux. The README links the page for Linux, and `setup-macos.md` says that it gives all the
  steps for Linux.

- **A session cannot replace OpenCode's binary in `~/.opencode/bin`.** OpenCode's installer puts
  it there on Linux, and the template protected `~/.local/bin` but not this directory. The
  template now has `~/.opencode/bin` in `sandbox.filesystem.denyWrite` and
  `Edit(/{home}/.opencode/bin/**)` in the denies, beside `~/.local/bin`; `harness permissions
  --apply` writes the `Edit` deny into the OpenCode and oh-my-pi lists. OpenCode's own updater
  runs outside the sandbox and still writes the directory.

- **A session cannot read `glab`'s configuration file.** Without a keyring, as on a Linux host
  with no Secret Service, `glab auth login` stores the token in `config.yml`, and the template
  denied a read of `gh`'s `hosts.yml` but of no `glab` file. The template now has
  `~/.config/glab-cli/config.yml` (Linux) and `~/Library/Application Support/glab-cli/config.yml`
  (macOS) in the `Read(…)` denies, in `sandbox.filesystem.denyRead` and in
  `sandbox.credentials.files`; `harness permissions --apply` writes both into the OpenCode and
  oh-my-pi deny lists. `glab` runs outside the sandbox, so it still reads its own file.

- **`harness trust` skips `.scratch/`.** A critic's probe clone or a source checkout there is a
  git repository, so the walk listed each one, and `--apply` trusted dozens of throwaway
  directories. The walk now skips a directory named `.scratch`, as it skips `.worktrees`. An entry
  that an earlier `--apply` wrote stays in `~/.claude.json`.

- **A model of `providers.toml` can fix its reasoning effort for both frontends, with `effort`.**
  Before, only OpenCode's own `options.reasoningEffort` held it, so oh-my-pi sent the effort that
  the agent asked for, or none. GWDG SAIA answers `high` slowly or not at all on some models, and
  a model whose default is `xhigh` needs `none`. `effort = "none"` gives OpenCode
  `options.reasoningEffort`, and gives oh-my-pi `reasoning = true`, a `compat.reasoningEffortMap`
  that maps each of its thinking levels to the effort, and `compat.reasoningDisableMode =
  "none-effort"`. Without `reasoning`, oh-my-pi 18.12.0 sends no effort; without the disable mode,
  a Qwen model on a generic host sends `enable_thinking` and no `reasoning_effort`. A model with
  neither `effort` nor `reasoning` gets `reasoning = false` under oh-my-pi, which sends no effort,
  as OpenCode does; before, oh-my-pi sent the agent's level, such as `high`. A probe of oh-my-pi
  18.12.0 against a local endpoint that recorded each request measured both: `effort = "none"`
  sent `reasoning_effort: "none"` at thinking `high`, `off` and unset, `effort = "medium"` sent
  `medium` at `high` and `none` at `off`, and `reasoning = false` sent no effort. One difference
  stays: when an agent turns thinking off, oh-my-pi sends `none`, and OpenCode still sends the
  fixed effort. A frontend's own `opencode` or `omp` table merges over `effort`. A blank `effort`
  exits 2.

- **The model providers of OpenCode and oh-my-pi are in one file, `providers.toml` beside the
  profile, and each provider is written once.** The profile held the same accounts twice, as
  `opencode_providers` and `omp_providers`, in each frontend's own keys. A provider of the new
  file is a table with neutral keys: `api` (`"anthropic"` or `"openai-compatible"`), `url`, `name`,
  `key` (`{env:VAR}` or `{file:PATH}`), `frontends`, and models with `name`, `reasoning`, `context`
  and `output`. `harness install` writes each provider into the `provider` object of
  `opencode.jsonc` and into oh-my-pi's `models.yml`. It writes the `url` of an `"anthropic"`
  provider without its `/v1` for oh-my-pi, whose client appends `/v1/messages`, and a `{file:…}`
  key as `!cat PATH`. The tables `opencode` and `omp` hold a frontend's own keys, of a provider or a
  model, such as OpenCode's `tool_call` and `reasoningEffort`. A literal key, an unknown key, an
  `"anthropic"` URL without `/v1` and a context limit of `models.toml` on a provider of the file
  exit 2 and name the file. For oh-my-pi the last one is new: such a limit joined the provider's
  table before. A model of oh-my-pi now has the `name` of its table. The placeholder of
  `opencode.jsonc` is `{providers}`, which `harness render` and `harness leaks` render empty.
  **Migration:** a profile that still has `opencode_providers` or `omp_providers` makes
  `harness install` exit 2. Write each provider once in
  `~/.config/research-harness/providers.toml`, then remove both keys from the profile.
  `examples/providers.toml` shows the form, and [profile.md](docs/src/profile.md#the-providers)
  maps each key to each frontend.

- **The hosts of the Claude Code network rules are in `settings/network.toml`, not in the settings
  template.** The template held each host twice by hand: 73 `WebFetch(domain:…)` rules in
  `permissions.allow`, one of them the placeholder `{extra_domain}`, and their mirror plus the infrastructure hosts in
  `sandbox.network.allowedDomains`, which `harness settings domains` checked. The new file has
  three arrays with comment headings: `allow` (72 hosts), `infrastructure` (17) and `deny` (empty),
  and a table `[deny_reasons]`. `harness install`, `harness render` of the template and the
  `harness settings` verbs generate the rules from it: `allow` X gives `WebFetch(domain:X)` and X in
  `allowedDomains`, with `*.X` when X is its own registrable domain; `infrastructure` X gives X in
  `allowedDomains` as written; `deny` X gives `WebFetch(domain:X)` in `permissions.deny`, except for
  an entry with a port, and X in `sandbox.network.deniedDomains`, with the reasons in
  `sandbox.network.deniedDomainReasons`, which Claude Code 2.1.302 reads. An optional overlay
  `network.toml` beside the profile adds its own entries, and a `deny` entry of either file removes
  each matching allow host from the generated lists. A URL, a port outside `deny`, `*.` in `allow`,
  a host in `allow` and `deny` of one file, a reason for no `deny` entry and an unknown key exit 2,
  naming the file and the key. The generated settings equal the earlier ones as sets of hosts, and
  every other key is unchanged. `harness settings domains` is removed: no hand-kept mirror is left
  to check. OpenCode and oh-my-pi do not read the lists; their output is unchanged.
  **Migration:** the profile key `extra_domain` is retired, and a profile that still has it makes
  `harness install` exit 2. Move its hosts into the `allow` array of
  `~/.config/research-harness/network.toml`, then remove the key. `examples/network.toml` shows the
  overlay.

- **`opencode_providers` in the profile is TOML tables, one `[opencode_providers.<name>]` per
  provider, the same form as `omp_providers`.** The JSONC text in a TOML string was hard to edit.
  `harness install` serialises each provider table as JSON and writes it as one entry of the
  `provider` object of `opencode.jsonc`, after the entries of the `context_limits`. A model id with
  `.`, `/` or `:` is a quoted key, such as `models."org/model:7b"`. Comments stay in the profile;
  the generated `opencode.jsonc` holds none. The check that a context limit names no provider of
  the profile compares the parsed names, not text, and still exits 2 with the same advice. The
  renderer gains one rule for this: a table placeholder alone on its line renders as the members
  of a JSON object, so `harness render` and `harness leaks` render the template too.
  **Migration:** a profile with the string form makes `harness install` exit 2, with a message that
  names the profile and the new form; there is no converter. Convert the profile before the next
  install: each top-level entry of the JSONC object becomes a table `[opencode_providers.<name>]`,
  each of its keys a TOML key, and each model a table `[opencode_providers.<name>.models."<id>"]`.
  `examples/profile.toml` shows the form.

- **Six remedies for the harness friction of the Claude Code loop.** The harness audit sorted 50
  failure lines of class *harness* into nine mechanisms; four were still open. Each remedy has its
  own cases in `harness test`:
  - A critic's or an advisor's `git init`, `git clone` or `git checkout` ran in the builder's
    worktree, in `Tasks` or in `Environment`, because a `cd` outside the agent's working
    directories is reset before the next call (9 lines). `sandbox-semantics.py` refuses a `git
    init` or `git clone` whose working directory, or target below it, is inside a work tree, with
    a message that names the reset. `julia-critic`, `part-critic` and `advisor` say that a probe
    needs no repository: `git diff --no-index` compares copies. The cases that let `git init` and
    `git clone` pass in the probe's own work tree now run in a directory that is no work tree.
  - `mutate.jl` wrote a list's result beside the list, under the worktree's `.claude/scratch/`,
    where the sandbox refuses the write (7 lines). It writes the result under
    `~/Research/.scratch/mutants/`, named for the package directory, the list and a hash of the
    list's path, and prints the path on its `result:` line; `gate.jl` reads the result from that
    line. The lists stay where they are.
  - A Kaimon `ex` without `ses` ran in another agent's session (part of 8 lines). The new hook
    `kaimon-session.py`, on `mcp__kaimon__ex|mcp__kaimon__manage_repl`, refuses an `ex` without
    `ses` and a `manage_repl` without `session`. `check_eval` takes only an `eval_id` and no session
    key, so the hook does not cover it. `build-part/evidence.md` says to probe in a fresh process
    when `start_session` times out twice, and its `manage_repl` restart, like the one in
    `rules/julia-code.md`, names the session.
  - The critic's `rsync` copy and `run-tests.jl`'s `copy_command` copied `.env.*` files, and the
    sandbox, which denies them, left temporary files that no one could remove (2 lines). Both
    copies exclude `.env` and `.env.*`.
  - A spec gave an isolated builder a file outside its repository (2 lines). `plan-parts` keeps a
    part's *Files* in one repository and makes a file elsewhere a dispatcher step; `spec-gate.py`
    reports `SPANS <repositories>` and exits 1 for a part, other than a `direct` one, whose *Files*
    span two. Over the 438 parts of the 200 task files, it reports only the parts of one archived
    task file whose `repository` cell names `Environment` and whose files are in `Harness/`.
  - `worktree.py` copied a stale `Manifest.toml` into a new worktree, and `harness install` read
    an unpulled checkout (3 lines). The hook copies the manifest only when it holds every package
    of the worktree's `[deps]` at a version inside its `[compat]`, and else says why. Pkg's
    `project_hash` is not the test, because Pkg computes it with an internal function whose input
    changes between Pkg versions. On the main checkouts of the tree, 8 of 43 manifests lie outside
    their own `[compat]`. `harness install` warns, without a fetch, when its checkout is behind its
    local `origin/main`.
  - oh-my-pi's guard extension and OpenCode's guard plugin run the R1 and R3 checks too. They run
    `sandbox-semantics.py --work-tree`, its work-tree check alone, on each shell call, because they
    have no sandbox for its other shapes; the check follows each `cd` of the command, since neither
    refuses a `cd … &&` form. They run `kaimon-session.py` on their names of the Kaimon tools,
    `mcp__kaimon_ex` and `mcp__kaimon_manage_repl` under oh-my-pi, `kaimon_ex` and
    `kaimon_manage_repl` under OpenCode. `harness install` copies both scripts into each
    frontend's `hooks/`.

- **`skills/build-part/edges.md` states the same-error-type guard case as a mechanism, in the
  present tense.** The example of the edge class "a case meant for one guard that a later guard
  also catches" told one part's history in the past tense. It now says that a fix which adds a
  later guard raising the same error type makes an `isa` test pass whether or not the earlier guard
  is dropped, so a named mutant survives. The citation and the advice to assert the refusing
  guard's own phrase are unchanged. The tense lint reports 7 hits in the file in place of 8.

- **OpenCode's default model is `opencode-go/deepseek-v4.1-flash`, on the paid OpenCode Go plan,
  in place of `opencode/deepseek-v4.1-flash-free`, Zen's free DeepSeek.** The default model is the
  dispatcher's seat, and a dispatcher whose free seat stops stalls the whole builder-critic loop.
  The builder's and the verifier's seats, and the free seats of the diagnostic agents, come from
  the user's `models.toml` and are unchanged here.

- **oh-my-pi keeps a fallback that only switches the provider.** The empty fallback chains of
  `harness.yml` also replaced a chain in `config.yml` that sends a model to the same model through
  another provider, such as `opendesign/deepseek-v4.1-flash` to `opencode-go/deepseek-v4.1-flash`.
  That model was the session's default and the `medium` tier's, so a rate limit on one provider
  stopped the session instead of moving it to the other account. The install reads
  `retry.fallbackChains` of `config.yml` and writes no empty chain for a model whose chain names
  only the same model, with or without a thinking level or as `<provider>/*`. A chain to another
  model, a key with no selector and a form that the install cannot read still get the empty chain,
  so a council seat still keeps its model. A change of that chain takes effect at the next install.

- **oh-my-pi: no revived agents, a Kaimon timeout of 120 s, a path guard that reads a pattern as
  a pattern, approvals returned to the caller, and no silent model fallback.** Five failures that
  only the oh-my-pi runs showed, with their mechanisms:
  - A parked agent was woken by `write agent://<name>` 11 times in 6 sessions, 3 of them by a
    sub-agent; a woken agent returned the output of its earlier run, or worked the same worktree
    beside its replacement. `OMP-DELTA.md` has the dispatcher continue an agent only by a new
    spawn with the last report as the handoff, also for a placeholder or empty report; the new
    `write` section of `UNDER-OMP.md` tells each agent with the write tool never to write to
    another agent; and the guard extension refuses a sub-agent's write to `agent://`, which it
    tells by oh-my-pi's `ctx.agent.kind` (`"sub"`, the session's `"main"`).
  - oh-my-pi cut an MCP call after 30 s in 141 of 445 runs. `mcp.json` gives Kaimon a `timeout` of
    120 000 ms, above Kaimon's own move of a slow eval to the background at about 30 s.
  - The path guard cut a word with a glob character back to its last `/`, so a pattern such as
    `/\[compat\]/` became `/`, which holds every denied path: 55 refusals in 32 runs. A glob now
    reaches only the names that its first glob segment matches, and the program argument of an
    awk, sed or grep is no path. Of the 65 such refusals in the transcripts, 52 pass; the other
    13 hold no pattern: a `find /`, which still refuses, a `tr / _`, and 11 heredoc bodies whose
    division `/` stands in a command that a word such as `tree` or `zip` in the body marks as
    recursive. 20 probe cases check both sides: 11 pattern forms pass, 9 path forms still refuse.
  - A sub-agent has no approval prompt: 9 prompts in 2 runs, and one builder dropped `--repo` from
    `gh pr create`, which then matched no rule and ran unasked under `yolo`. `UNDER-OMP.md` has a
    sub-agent return a command that needs approval to its caller, and the finish builder return
    `gh pr create`; `harness.yml` ends `bash.patterns` with a `prompt` for `gh pr create*`, so the
    command asks with or without `--repo` unless `-R` or `--repo` names an organisation first.
    Claude Code's template is unchanged: it already asks for an unmatched command.
  - After one rate limit, oh-my-pi moved a critic seat to another model in 2 runs, through
    `retry.fallbackChains`. `harness.yml` gives each model of an agent or a seat an empty chain,
    which oh-my-pi's exact-model lookup takes before a role or `default`, so a seat fails on its
    own model. The session's model loses its chain too where an agent shares it.

- **OpenCode: two levels of sub-agents.** `opencode.jsonc` sets `experimental.subagent_depth` to
  2, so that a builder that the dispatcher spawns can spawn `julia-branch-verifier` or a `reader`.
  OpenCode allows one level by default: in a probe, `julia-builder` could not spawn `reader` and
  got "Subagent depth limit reached (1)".

- **The builders reread the text of their change as the last step of every round.**
  `julia-builder` (step 9) and `part-builder` (step 8) list each comment, docstring, message,
  `CHANGELOG.md`, `KNOWN_ISSUES.md`, README and docs line that the diff adds or changes, each one
  in or next to a changed block, and each one that names what the diff changes; they check each
  claim against the code, the spec or a short command, and fix what is false, has no support, is
  stale, tells history, records a branch-caused defect in `KNOWN_ISSUES.md`, or breaks the file's
  form. A fix round rereads the text that its fix adds, changes or makes false; the finish rereads
  the whole branch before the verifier and fixes text only. A new *Text checked* table in the
  report lists the lines checked and fixed, and `build-part` and `build-reviewed` hold a report
  without it back from the critic. Before, no build step reread the text: the builders left it to
  the verifier, which runs once after the last critic, so 51 of 80 false text lines in the audit
  sample were found after the PASS or merged false. In a replay on 48 recorded heads the text pass
  found 49 of 76 such lines (64 %), with a median of 2 false alarms per unit. A lint script over
  the diff found 12 of the 33 lines of its classes (36 %) with 260 false alarms, and is not added.
  The critics and the verifier are unchanged.

- **The builders write and run mutants of their own change.** `julia-builder` and `part-builder`
  write one mutant per guard, branch, comparison and decided edge that the change adds or
  changes, in any language, and run each before they return; a fixer does the same for its fix.
  Each survivor is closed with a test or justified as no-defect (equivalent, dead code, or message
  text that no clause names), and a new *Mutants* table in the report lists every mutant with its
  verdict. `build-part` and `build-reviewed` hold a report back from the critic while the table
  is missing or holds an open survivor; `evidence.md` adds the kind *own* to *Which mutants run*.
  Before, `julia-builder` ran only the named mutants and wrote no others, so a decided edge with no
  named mutant got no test. In a replay on 31 recorded round-1 heads the builders' own mutants
  found 29 of 42 tests that cannot fail (69 %), in every language, with a median of 2.5
  no-defect survivors per unit; the generated sweep of `mutants.jl` found 5 of 10 Julia lines,
  none beyond them, and timed out on 2 of 3 large-package units, so it stays where a plan's §L
  asks for it. The critics are unchanged.

- **`plan-parts` checks the facts of each spec before it is final.** One `reader` agent per part
  measures each fact that the part's section states, and each fact of another section that its
  clauses rest on, at `origin/main` of the part's repository, and marks it `holds`, `false` or
  `cannot`; the planner fixes each `false` fact before the build. The brief is
  `skills/plan-parts/premise-check.md`. On 21 recorded specs the same check found 96 false facts
  at 0.24 false alarms per spec, for about $1 per spec, but only 4 of the 18 stale premises that
  cost a loop a round or an advisor call, so it is a check of stated facts, not a guard against
  stale specs. It runs in a `reader`, not in the planner's context, because that is the measured
  form and the planner reads its own facts as true. `calls.toml` has the new edge.

- **OpenCode: the file tools are refused outside the allowed directories, and a `**/` read deny
  also binds a file of the project root.** OpenCode v2's built-in rule set allows every path and
  the last matching rule wins, so a path outside every `external_directory` allow entry was
  allowed; the absolute read denies of the credential files do not bind the `read` tool, so they
  did not close that gap. The generated block starts
  `external_directory` with `"*": "deny"`, before the allow entries. v2 matches a read pattern
  against the path relative to the project root, with `*` crossing `/` and both ends anchored, so
  `**/.env` did not match `.env` in the root and `**/*.pem` did not match `x.pem`. Each `**/X`
  read rule is followed by its root form `X`; `harness permissions` reports their count, and
  `plugins/guard-paths.json` leaves them out, because the path guard tests absolute paths, where
  `**/X` already matches.

- **The OpenCode agents `local` and `qwen-worker` are retired.** They ran a local model for
  offline work and were an experiment; no run of 2026-10-02 to 2026-10-16 used either. Every
  OpenCode agent is rendered from `agents/`, so the adapter drops `adapters/opencode/agents/`
  and its checks. `opencode.jsonc` keeps the local model as `small_model`. `harness install`
  reports the two installed copies as EXTRA, with the command that removes each.

- **`harness install` adds each key of the settings template that `~/.claude/settings.json`
  lacks.** It replaced the four sections `permissions`, `hooks`, `sandbox` and `modelSettings` and
  installed no other key, so `cleanupPeriodDays` of the template never reached the installed
  settings. A key that the file has keeps its value, so the model and the effort that the app
  writes stay. The dry run shows each added key in its diff, as `null` against the template's
  value. A key of the template that the user deletes from the file comes back at the next
  install; to keep another value, set it in the file. A missing settings file is created with
  every key of the template.

- **New: three audit scripts measure the instruction files.** `instructions.jl` writes one table of
  the agents, skills, rules, commands and global files of a harness checkout, the tree's own
  instructions and rules, every `CLAUDE.md`, every evidence page and every memory file: tokens,
  when each loads, how many runs loaded it in a window, and which failure classes of the
  taxonomy cite it. A load is what the transcripts record: the `instructions` record at the start
  of a Claude Code run, a rule or `CLAUDE.md` that loads on a Read, a Skill call, an agent type, a
  slash command, or a Read of the file. `citations.jl` checks what these files cite: each path,
  command, long flag, tool name, agent and skill. It reads the flags from the help of `git`, `gh`,
  `glab`, `juliaup`, `rtk`, `jq`, `rg` and `harness`, and from the source of a script it finds.
  `tense-lint.jl` reports each word that dates an instruction file or tells its history, the list
  of `rules/instruction-files.md`, outside code, quotations and mentions, and exits 1 on a hit.

- **Transcripts stay 90 days, and the one-hour prompt cache of three agents takes effect.** The
  settings template sets `cleanupPeriodDays` to 90. Claude Code deletes a transcript after 30 days
  by default, and a re-measurement two weeks after a change must still read the baseline of the
  two weeks before it. `harness install` writes the `cacheTtl:` line of an agent below a new
  `experimental:` line. Claude Code 2.1.299 to 2.1.301 reads an agent's prompt-cache TTL there
  alone and ignores a top-level `cacheTtl:`, so the `cacheTtl: 1h` of `julia-pr-shepherd`,
  `julia-test-runner` and `ci-triage` had no effect: from 2026-10-11 on, 39 shepherd runs wrote
  32.7 M tokens to the 5-minute cache and none to the one-hour cache. Claude Code still refuses
  the one-hour TTL of an agent while a subscription is in overage, and a `subagentPromptCacheTtl`
  setting or `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL` takes precedence over the agent. The sources
  keep `cacheTtl: 1h`; OpenCode and oh-my-pi drop it, as before.

- **Waits move out of the large contexts, and builders get the rule for comments.** In 14 days of
  transcripts, 161 of the 182 cache rewrites of `julia-pr-shepherd` followed a CI wait
  (`gh run watch`, `gh pr checks`), 40 % of its input cost, and 32 of the 40 rewrites of
  `part-builder` followed a resume after its critic. A sub-agent's cache lives 5 minutes; the
  `cacheTtl: 1h` of the shepherd's frontmatter gave no one-hour write in its 39 runs from
  2026-10-11 on. So `julia-pr-shepherd` no longer waits for CI: it pushes, names the runs of the push and the
  `gh run watch` command for each, and its caller waits. `build-reviewed` spawns a new
  `part-builder` for each later round, with the last report as the handoff note, as `build-part`
  does for `julia-builder`. The two facts about reading a red `gh run watch` move to `ci-triage`.
  `julia-builder` and `part-builder` state that a comment or docstring tells no history and names no
  part, clause or round; only the critic's file and the CHANGELOG rule said so. `build-part` asks
  its session to say so when it does not run on sonnet: all 32 dispatcher sessions of the skill in
  the window ran on Opus. `transcripts.jl` records what each run waited on before a cache rewrite,
  and report 7 of `report.jl` lists the three most frequent per agent type.

- **New: the audit scripts in `scripts/audit/` measure the harness from its own transcripts.**
  `transcripts.jl` reads the sessions of Claude Code, OpenCode and oh-my-pi in a window of time
  and writes one table of runs: agent type, model, effort, tokens by kind, input cost, tool calls,
  verdict, part, pull requests, the rules that loaded, and the cache rewrites after a pause.
  `report.jl` turns it into the cost per part and tier, the critic rounds to a PASS, the advisor
  and arbitrator calls, the largest tool results, the first-call context per agent type and, with
  the output of one `gh api graphql` query, the commits and checks of each loop pull request.
  `sample.jl` draws a seeded sample of parts as dossiers for a failure taxonomy, and `taxonomy.jl`
  counts the readers' failure lines. `crosscheck.sh` computes two totals again with `jq`, and they
  must agree to the token. Output tokens stay out of the cost, because most transcripts do not
  record them completely.

- **The pre-push case of K35 passes inside a real `git push`.** `prepush_case` linked its tools
  from the PATH, and inside a git hook git puts its exec path first there, so the case linked the
  `git` of `libexec/git-core`. On macOS, that `git` started from a link looks for `git-upload-pack`
  beside the link, so the hook's `git clone` failed and every push to `main` was refused, while CI
  and a plain `harness test` passed. The case links its tools without a `git-core` directory, and
  `harness test` runs it a second time with git's exec path first, as a hook does.

- **The quick fixes: K10, K16, K26, K27, K29, K30, K31, K32, K33, K34, K35 and K68 leave
  `KNOWN_ISSUES.md`.** A stray settings file nested deeper than the JSON parser reads is a warning
  line of `harness install`, as one that is not JSON is, not a traceback (K68). Under OpenCode an
  edit of the installed `~/.claude/rules/**` is a deny, as under Claude Code: the OpenCode-only
  `ask` that came after the template's deny is gone, from `opencode.jsonc` and its fixtures too
  (K10). The OpenCode guard plugin also checks the form without `rtk` when white space comes
  before `rtk` or a tab after it, so ` rtk git add -A` and `rtk<tab>git add -A` are refused (K27),
  and a `$OPENCODE_CONFIG_DIR/guard-paths.json` that is present and cannot be read or is not JSON
  refuses every `shell` call, as a missing global list does (K26); `docs/src/components/adapters.md`
  says so. The oh-my-pi path guard drops a leading `:` before `./` and `../`, as before `/` and
  `~`, so `write {"path": ":../.claude/hooks/x.py"}` from `~/Research` blocks (K16). New probe
  cases give the OpenCode guard plugin a context with no `location`, where the session's directory
  is the `node` process's (K29), and a guard script that prints a `deny` decision (K30).
  `harness leaks --commits` labels a hit in a path that git quotes, such as `café.txt` or
  `a"b.txt`, with the path, not git's quoted form (K31). New cases of the leak gate run
  `cmd_leaks` on a fixture whose `origin` is not this checkout's (K32), take an evil merge whose
  paths are each named once, one of them differing from the second parent only (K33), and a merge
  whose resolution adds a leak line that neither parent has (K34); a case in `harness test` runs
  `.githooks/pre-push` on a fixture checkout with stubs of gitleaks and `bin/harness`, and checks
  the `origin` URL that `harness leaks` sees in the hook's clone (K35). K75 records that a `~`
  with no `/` after it, as in `read {"path": "~.netrc"}`, passes the oh-my-pi path guard.

- **No public file cites a notes page of the tree: K66, K67 and K70 leave `KNOWN_ISSUES.md`.**
  `adapters/claude/CLAUDE.md`, `RTK.md`, `opencode.jsonc`, `githooks/pre-commit`,
  `launchagents/claude-autocommit`, four rules and three skills named an `Environment/Notes/` page
  that this repository does not hold, and `launchagents/kaimon.plist`,
  `scripts/known-issues-similar.py`, `scripts/session-tokens.py`, `skills/build-part/SKILL.md`,
  `hooks/worktree.py` and `rules/generated-hooks-and-workflows.md` named one by its file name. A
  sentence that held only the pointer is gone; a sentence that also states a fact or an
  instruction keeps it. `rules/instruction-files.md` says "an evidence page" and "the hooks page".
  The tree instructions keep the pointers (K66, K67). K73 records six citations of a task file,
  another class. The case of `install_cases.target_cases` for an OSError in the write captures the
  plan line that `install_file` prints, and asserts it, so `install.selftest()` prints no stray
  `x.md  INSTALL` line (K70).

- **OpenCode's default model is `opencode/deepseek-v4.1-flash-free`, Zen's free DeepSeek, in
  place of `opencode-go/deepseek-v4.1-flash`.**

- **The docs checks and `run-tests.jl`: K39, K50, K51 and K53 leave `KNOWN_ISSUES.md`.** The log, the
  times file and the one-process driver of a `run-tests.jl` run carry its process ID after the
  date stamp, so two runs of packages of one name, started in one second, write files of their
  own; a case asserts that their logs differ and name each run's process ID (K39). A throw in the
  setup of a figure component, such as `<WalkThrough name="instal" />`, makes `npm run docs:build`
  exit 1: an error handler of the theme logs it during the server render and sets the exit status,
  where VitePress went on to `build complete` and exited 0 (K50). The effort of a walk-through box
  passes only when an entry of `calls.toml` gives the box's agent that effort from a caller that a
  skill or agent box of the same walk-through shows; a spawn at that effort by any other caller no
  longer passes (K51). The colour scan of `docs:check` also refuses a CSS named colour as a quoted
  string or after `fill`, `stroke` or `color`, such as `const TOKEN = 'red'`; `none`,
  `currentColor`, `transparent` and `inherit` pass, and so does an accent name of `figures.css` as
  a quoted string after `accent`, as in `accent: 'teal'` (K53).
  `docs/src/components/other.md` says that `repo-drift.js` reports `TagBot.yml` as missing in an
  experiment, as expected, and `docs/src/components/harness.md` names the checks of the targets
  that `harness install` makes before it writes.

- **Seven small fixes in the Python code, and one decision: K8, K11, K20, K21, K46, K47, K62 and
  K63 leave `KNOWN_ISSUES.md`.** K8 is closed by the user's decision: no `ask` rule surfaces an
  edit of the instruction sources, because the git history and the pull request are the review of
  such an edit. The stamp `~/.claude/.harness-install.json` names each source of this repository
  below the profile's `harness` path, whatever checkout runs `harness install --apply`, so a dry
  run from a worktree with the same sources no longer lists the stamp as `REPLACE`, and the `SessionStart` hook reads
  the profile's checkout. With no `harness` key the stamp names the running checkout, as before,
  and a `harness` value that is not an absolute path exits 2 (K11). `omp_agent_cases` uses
  `Scratch.tail` in place of its own copy (K20). A `[claude]` model that is not a plain YAML
  string, such as the Bedrock ID `us.anthropic.claude-opus-4-1-20250805-v1:0` or the Vertex ID
  `claude-opus-4-1@20250805`, loads and is written into `model:` as JSON writes the string; a
  model with a control character, or a word that YAML reads as a boolean or null, still exits 2
  (K21). A stray settings file whose `allow`, `ask` or `deny` is not a list is one warning line
  that names the file and the key, not one rule per character (K46). The merge of
  `~/.claude/settings.json` keeps a tab indent, and writes a one-line file on one line. When it
  writes the file, a number outside the owned sections that it would write in other text, such as
  `1.10`, `1e400` or `1E5`, makes the dry run and `--apply` exit 2 with one line that names the
  key, and nothing is written (K47). The `PATH` check of the units fails an element at or below
  `$TMPDIR` or its real path, `/var/folders` or `/private/var/folders`, which the live sandbox
  lets a session write; a session's working directory has no fixed value and stays a recorded
  limit, K71, in K62's place (K62). A curated skill that fails `parse_file` is one wrong case of
  the skill-triggers cases and one of the `calls.toml` cases of `docs.py`, and `harness test` goes on to its summary line, where it
  exited 2 with none (K63). The scratch
  profile of the install cases names this checkout as `harness`. The comment of `[claude]` in
  `examples/models.toml`, `docs/src/architecture.md` and `docs/src/components/other.md` state the
  new rules of the model and of the `PATH`.

- **Nine missing cases and checks: K6, K15, K17, K19, K45, K49, K52, K64 and K65 leave
  `KNOWN_ISSUES.md`.** The contract sweep runs one verb through `sweep.run`, whose timeout is a
  parameter; a case gives it a child that outlives 1 s and passes the result through the sweep's
  own checks, now the functions `dry_run_ok`, `refused_ok` and `applied_ok`, each of which counts it
  wrong. The sweep's own timeout stays 120 s (K6). A probe case writes
  `[~/.zshrc#1A2B]`, an exact-file deny, so it blocks only when `writePath` drops the tag (K15). A
  case of `harness leaks` shows that it renders each adapter's `TEMPLATES` (K17), and one calls
  `frontends.load()` twice on an adapter that lacks a member (K19). `harness test` requires each
  code span of `docs/src/example-tree.md` with the shape of a component's name, a script or a
  hyphenated lowercase name, to name a component (K45). `docs:check` requires one card width per
  column on every walk-through (K49). `harness test` reads every
  `docs/figures/walkthrough-*.toml` on disk, tracked or not, as the site's data loader does (K52).
  In the hook probe's `[inst-drif]` group, a failed `harness install --apply` is one wrong case
  with its exit status and last line, and the group stops there; a case in `setup_guard_cases`
  shows it (K64). The no-julia `PATH` of the precondition cases is a scratch directory of links to
  `git` and `sh`, so a `julia` in `/usr/bin` takes neither with it (K65).

- **The generated-by comment of an OpenCode agent names its source, and six stale comments and
  docs say what the code does.** Each agent that `harness install` renders for OpenCode reads
  "Generated by `harness install` from agents/<name>.md of the harness repository", oh-my-pi's
  wording, in place of "from ~/.claude/agents/<name>.md" (K7). The next `harness install` dry run
  therefore shows every installed OpenCode agent as a change: 22 with the example model tables, the
  20 of `agents/` and 2 council copies. The header of `scripts/fatou-lsp.jl` names its two
  includers, `julia-methods.jl` and `fatou-lsp-test.jl` (K40); the usage comment of
  `scripts/wiki-lint.jl` names the five trees of `SCOPES` (K41); `scripts/julia-callers.jl` and
  `scripts/fatou-lsp.jl` state their claim inline and cite no notes page outside the repository
  (K42); the description of the `which-model` skill names the tier `small` of its `model:` (K43);
  and `agent-workflows/repo-drift.js` and `agent-workflows/README.md` say that `harness workflows`
  installs into `Packages/` and `Experiments/` alike and `TagBot.yml` only into packages, and cite
  only tracked files (K44). K7 and K40–K44 leave `KNOWN_ISSUES.md`. The citations of the same
  notes page in `rules/julia-code.md` and `skills/julia-structure/SKILL.md` stay, because they are
  installed into a tree that holds the page: K66. Three other files that cite a notes page outside
  the repository are K67.

- **Four tracebacks of `harness` become one line and exit 2: K4, K9, K48 and K60 leave
  `KNOWN_ISSUES.md`.** Exit 1 means "changes to make" in the verb contract, so a traceback with
  exit 1 read as a pending change. A settings file that is not UTF-8, not JSON, JSON but not an
  object, JSON nested deeper than the parser reads, or an object whose `permissions` is not an
  object makes `settings surface`, `compare`, `twins` and `domains` exit 2 with one line that
  names the file and what is wrong with it. Such a `~/.claude.json`, or one whose `projects` is
  not an object, does the same for `trust` (K4). The merge of `~/.claude/settings.json` refuses
  deep nesting the same way. `harness install` now checks every target of every frontend and of
  the Julia environment before it writes anything. Before, only the Claude Code layer had this
  check. A symlink at a target, or at a directory above one, is refused and not written through.
  A directory at a target is refused too. In the dry run and under `--apply`, each refusal is one
  line that names the target once and what it is, and nothing else is printed (K9). A target with
  a change that the user cannot write, or a new target below a directory that cannot be written,
  makes `--apply` exit 2 with one line, before any file or backup is written. So does a target
  whose mode the install changes and that another user owns, because only the owner can change
  a mode. The dry run prints its whole plan and its count line, then that line, and exits 2, so
  that a session, which cannot write the installed files, still sees the plan (K48). An `OSError`
  in the write itself, from a full disk say, also exits 2 with the target. A backup now has mode
  0600, whatever the mode of the file it keeps, so a backup of a 0644 file is no longer readable
  by others, and a backup never carries a 0444 that blocks the next one. A permission rule
  outside `~/.claude/settings.json` with a lone surrogate prints it as `\ud800`; the dry run no
  longer stops with `UnicodeEncodeError` (K60). New cases in `harness test` show each refusal: 30
  in the contract sweep for K4, 17 in `install_cases.target_cases`, and one more input in the
  settings-merge cases of the Claude Code adapter. `claude_plan` takes no `root` any more, because
  the target check left it. A stray settings file nested too deep still ends the dry run in a
  traceback (K68).

- **`harness install --apply` with no `julia` exits 2 with one line, and new cases show K18's fix
  and measure the leak gate's limits.** With a change pending in the Julia environment and no `julia` that starts
  (none on the `PATH`, or one that is not executable), the apply exits 2 with
  `julia cannot be started (…): it is not found on the PATH, or not executable; install Julia with
  juliaup`, in place of a `FileNotFoundError` traceback and exit 1; a `julia` that starts and
  fails keeps `Pkg.instantiate failed in …`, and the dry run still starts nothing. A new case in
  `harness test` (`precondition_cases`) runs the dry run on a scratch `HOME` with no
  `~/.claude/skills/` and shows exit 1 with its count line: K18, fixed by `8a99f73`, which
  replaced the OpenCode skill links with own copies, and leaves `KNOWN_ISSUES.md`. Four cases in
  `commit_cases` measure the limits of the leak gate that `docs/src/security.md` states:
  `harness leaks --commits` reports no hit for a leak string only in a commit's author name, only
  in the message of an annotated tag on a listed commit, or only in a `git notes` note on one, and
  one hit for the same string in the commit's message. A failed setup install no longer turns
  the cases after it into a `FileNotFoundError` traceback or into wrong cases that name a
  follow-on file: `restart_cases`, the Claude Code adapter's `layer_cases`, the OpenCode
  adapter's `install_cases` and the oh-my-pi adapter's `omp_cases` each report it as one wrong
  case with the install's exit status and last line, and that group of cases stops. A new case,
  `setup_guard_cases`, runs the three adapter groups with every install failing and checks this.
  With a curated skill that fails `parse_file`, `harness test` now prints the
  frontmatter case's `BAD` line that names the file, prints no traceback, and exits nonzero; K23
  and K25 leave `KNOWN_ISSUES.md`. It still ends early, in the skill-triggers cases, with exit 2
  and no summary line: K63.

- **No session changes RTK's configuration, its user filters or its filter trust store.** RTK
  keeps the SHA-256 hashes of the filter files that it may apply in `trusted_filters.json`, in its
  data directory, which a session must write for the tracking database. A session could write a
  project's `.rtk/filters.toml` and trust it there, and a filter can rewrite what every later
  agent sees. The settings template now denies that file to the `Edit` tool and in the sandbox's
  `denyWrite`, in both of RTK's data directories (`~/Library/Application Support/rtk` on macOS,
  `~/.local/share/rtk` on Linux). On macOS, where the same directory holds `config.toml` and
  `filters.toml`, it denies those two files too; on Linux they are under `~/.config`, which is
  denied already. Only `rtk trust`, `rtk untrust`, `rtk init` and `rtk config` write these files,
  and the user runs them outside the sandbox. `harness permissions --apply` carries the four
  denies into OpenCode's list.

- **No session writes a `systemd --user` unit or juliaup's own directory, and RTK can write its
  data on Linux.** The settings template denies `~/.config/systemd/user` and
  `~/.local/share/systemd`, the two directories from which `systemd --user` loads a user's units,
  to the `Edit` tool and in the sandbox's `denyWrite`, as it denies `~/Library/LaunchAgents`.
  `~/.config` was denied already; the second directory was not. It denies `~/.juliaup`, where
  juliaup's upstream installer puts `juliaup` and the `julia` launcher, the same way. RTK's Linux
  data directory, `~/.local/share/rtk` (the tracking database, the tee spool and the hook markers),
  joins `allowWrite` beside `~/Library/Application Support/rtk`; its Linux configuration directory,
  `~/.config/rtk`, stays denied. `harness permissions --apply` carries the three denies into
  OpenCode's list.

- **The three launch agents have `systemd --user` units for Linux, and `claude-autocommit` pushes
  to a branch per machine.** `systemd/` holds `kaimon.service`, `julia-update.service` with
  `julia-update.timer`, and `claude-autocommit.service` with `claude-autocommit.timer`, templates
  of the profile like the plists (`harness render systemd/<name>`). Each runs the program, the
  arguments, the environment and the `PATH` of its plist, on the same schedule; the server restarts
  on exit, and both timers are `Persistent=true`. The new module `lib/harness/units.py` checks
  this in `harness test`, with the example profile. It refuses a unit key that it does not read,
  such as an extra timer trigger, and checks that every element of a `PATH` is an absolute
  directory that the settings template keeps out of a session's writes, or a system directory. CI's
  new `systemd` job renders each unit on `ubuntu-latest` and runs `systemd-analyze verify --user`
  on it. `claude-autocommit` pushes the local `main` to `$CLAUDE_AUTOCOMMIT_BRANCH`, `main` when
  unset; the plist and the unit set it from the new optional profile key `autocommit_branch`,
  which `harness render` fills with `main` when the profile has none. `harness leaks` and CI's
  gitleaks step now also render `claude-autocommit.plist` and the five units. Installing a unit
  stays a step by hand.

- **OpenCode loads `opencode-anthropic-login-via-cli` again, pinned to 1.7.0.** OpenCode v2
  refused 1.6.1 at every start ("Plugin must export a default definition with an id and an effect
  or setup function"), so the `anthropic` provider had no login. The adapter named `@latest`, but
  OpenCode keeps the version it fetched first under that name and never fetched 1.7.0, the first
  release with a v2 export. The pin also means a later release loads only after a review and a
  new pin.

- **The deny lists refuse the login stores of OpenCode and oh-my-pi.** A sandboxed Claude Code
  session could read OpenCode's `~/.local/share/opencode/auth.json` (every provider key that
  `opencode auth login` stores) and `mcp-auth.json`, and oh-my-pi's `~/.omp/agent/agent.db` with
  its write-ahead log `agent.db-wal` (the `/login` credentials). The settings template now denies
  the four paths in `permissions.deny` (`Read`), in `sandbox.filesystem.denyRead` and in
  `sandbox.credentials.files`, each directly after the `~/.omp/agent/.env` entry. The OpenCode
  `opencode.jsonc` and `plugins/guard-paths.json`, and with them the oh-my-pi
  `extensions/guard-paths.json`, add the four paths, as `harness permissions` derives them from
  the template; they already denied all of `~/.local/share/opencode/`. Each frontend still reads its own store, because the denies act on an
  agent's tools and commands, not on the frontend's process.

- **`scripts/base-tree.jl` puts the tree of one commit into a directory, with no permission
  prompt.** The builders and critics of the loop need the unmodified tree for the "on the
  unmodified tree" column of `evidence.md`, and wrote it with `git archive -o <file> <ref>` and a
  second `tar -x` call: about one call in five, and each one asks, because `-o` writes any path
  from outside the sandbox. A worktree-isolated agent has no other choice, because Claude Code
  refuses a pipeline that holds `git` there. `base-tree.jl <package> <ref> <dir> [<path> ...]`
  does it in one call, refuses a directory that is not empty, and prints the number of files and
  the commit. `evidence.md` names it in its rules for a row and in its table of tools, and
  `julia-pr-reviewer`, which is worktree-isolated and used `-o` too, names it for a probe on the
  base.
  `scripts/base-tree-test.jl` checks it on the commits of this repository, in `julia.yml`'s matrix
  and in the selection of `.githooks/pre-push`.

- **Performance is a trade against simplicity, not a limit on it.** `rules/julia-code.md` named
  performance as the third limit of a simplification and kept only the version that is not slower,
  so a reviewer rejected a much shorter implementation for a loss of about 10 %. The rule now keeps
  readability and comprehensibility as limits, and weighs performance as an equal: measured at
  more than one system size, judged by how the loss scales and by how much clarity it buys, with
  no fixed threshold, and never a reason on its own to reject a simplification. The reviewer's
  `quality` finding asks for the trade measured per size.

- **The two timer jobs run on Linux, and four scripts have a test that CI runs on Linux.**
  `julia-update.jl` branches on the system once and stops with an error on a system that is
  neither macOS nor Linux. On Linux it reads the Kaimon server's binary from `/proc/<pid>/exe`,
  without its ` (deleted)` suffix, because `ps -o comm=` prints only a 15-character name there;
  it restarts the server with `systemctl --user restart kaimon.service`, notifies with
  `notify-send`, names `journalctl --user -u julia-update.service` as its log, and reads no
  profile. On both systems it finds `lsof`, `ps`, `launchctl`, `systemctl`, `osascript` and
  `notify-send` on the `PATH`; a missing `lsof` is now a failure ("cannot read the server") and
  not "no server", a failed restart, or one with no service manager on the `PATH`, is a failure
  in the log where it ended the job with a stack trace, and a missing notifier leaves the log line only. `claude-autocommit`
  takes its lock in `$XDG_STATE_HOME`, or `~/.local/state`, on Linux, and in `~/Library/Logs` on
  macOS as before. New tests: `scripts/julia-update-test.jl`,
  `launchagents/claude-autocommit-test.jl`, `githooks/pre-commit-test.jl` (the hook is
  unchanged) and `scripts/fatou-lsp-test.jl`, in `julia.yml`'s matrix on `ubuntu-latest` and in
  the selection of `.githooks/pre-push`. `julia.yml` also runs on a change in `launchagents/` or
  `githooks/pre-commit`.

- **OpenCode's rtk plugin finds `rtk` on the `PATH`**, as Claude Code's hook `rtk hook claude`
  does, in place of the fixed path `/opt/homebrew/bin/rtk`, which exists on a Mac with Homebrew
  only. `harness install` warns when no `rtk` is on the `PATH`; the warning leaves its exit status
  as it is. When OpenCode's `PATH` has no `rtk`, each command runs unchanged, as before. The probe
  runs the plugin with a fixture `rtk` on the `PATH` of `node` alone, and with none there.
  
- **The docs pages describe OpenCode's and oh-my-pi's own copies and the shared model tables.**
  The pages on the skills, the hooks, the adapters, the profile and the other components, and the
  architecture, setup, command and dependency pages, still named the links in `~/.agents/skills/`,
  the guard scripts of `~/.claude/hooks/` under the other frontends, the `[opencode.*]` tables
  and the `@opus` roles of oh-my-pi. They now name each frontend's copies, the tables that
  OpenCode and oh-my-pi share with `[opencode]` and `[omp]` over them, the context limits and the
  verify seat of a council. `examples/models.toml` names `harness.yml`, not `config.yml`.

- **`harness install` no longer writes oh-my-pi's `config.yml`; its keys go to the overlay
  `~/.omp/agent/harness.yml`.** oh-my-pi's setup and its settings panel write `config.yml` and
  rewrite it as YAML with keys of their own, such as `setupVersion` and `theme`; the install
  replaced the whole file, so oh-my-pi lost them and ran its setup again at almost every start.
  oh-my-pi reads each file that `PI_CONFIG_FILES` names after `config.yml` and over it, and never
  writes one; it loads the agent directory's `.env` before. So `harness.yml` holds the approval
  mode, `bash.patterns` and `modelRoles.default`, and one line in `~/.omp/agent/.env`,
  `PI_CONFIG_FILES=~/.omp/agent/harness.yml`, makes oh-my-pi read it. The install warns, with that
  line, when neither its environment nor the `.env` names the file; it reads the `.env` for that
  key only, prints none of its values, and never writes it. The docs pages on oh-my-pi say so, and
  no longer name the approval mode `write`, the `@opus` roles or the `[omp]` table.

- **`harness install` owns `modelSettings` of `~/.claude/settings.json` too**, beside
  `permissions`, `hooks` and `sandbox`. `modelSettings` holds each model's effort and
  auto-compact window, which OpenCode and oh-my-pi take from `models.toml`; so Claude Code's come
  from the settings template. An `/effort` or `/autocompact` in the UI holds until the next
  install, which shows it in its diff and replaces it. The template's `modelSettings` takes the
  values of the user's live file: `effortLevel` `medium` for `claude-opus-5`, `claude-opus-5-5`,
  `claude-sonnet-5` and `claude-sonnet-5-5`, where the template held `high` for the two 5 models,
  and `autoCompactWindow` 100000 for `claude-haiku-5-5`, the key that `/autocompact` writes, so
  that Haiku 5.5 stays below its price step at 100K input tokens, as under the other frontends.

- **OpenCode and oh-my-pi keep their own copies, and oh-my-pi follows OpenCode's model layer.**
  `harness install` copies the Claude Code layer's `RTK.md`, `instructions/`, rules, the four
  guard scripts and the curated skills into `~/.config/opencode/` and `~/.omp/agent/`. Every
  copied text, rule and agent names the frontend's own copies, not `~/.claude/`
  (`frontends.relocate`). OpenCode's `instructions` and `AGENTS.md` of oh-my-pi import those
  copies, and both guards run the scripts from `hooks/` beside them. The install removes the
  links that it wrote to `~/.agents/skills/`, and writes nothing there. oh-my-pi reads the skills
  through `skill://`; its guard lets `read`, `grep` and `bash` reach its copies of the skills, the
  rules and the instructions, and keeps the rest of `~/.omp` closed.
  **OpenCode and oh-my-pi share one set of model tables** at the top level of `models.toml`:
  `models`, `model_overrides`, `model_variants`, `variants`, `reasoning_effort`, `councils` and
  `context_limits`. `[opencode]` and `[omp]` hold the same sub-tables, and each of their keys
  replaces the shared one for that frontend alone, so a file of the earlier form with complete
  `[opencode]` tables still loads. `[claude]` stays Claude Code's table of the tiers. Tiers
  directly in `[omp]` exit 2 and name `[models]`, and so does an unknown top-level table. So
  oh-my-pi's agents get their model and thinking level as OpenCode's do, and oh-my-pi runs the
  council of critics too. An agent's own `effort` no longer sets its thinking level, as it sets
  no variant under OpenCode. A council seat with `verify = true` judges each verify round alone,
  under both frontends. A new table, `context_limits`, caps
  the input tokens of a model: OpenCode gets a `limit` in its `provider` object, oh-my-pi a
  `contextWindow` in a new `models.yml`, which compaction reads. A new optional profile key,
  `omp_providers`, holds oh-my-pi's own providers, one table each, as `opencode_providers` holds
  OpenCode's; the install writes them into `models.yml`. Name a provider as OpenCode names the
  same account, such as `azure-cognitive-services` for Claude on Azure, so that `models.toml`
  holds one model string for both frontends. An `apiKey` there must name an environment
  variable or be a `!command`; a literal key stops the install, and the message does not show
  it. oh-my-pi's approval mode is
  `yolo`: its deny and prompt patterns, the `eval` deny and the guard extension still apply.
  `config.yml` keeps only `modelRoles.default`. K25 stays: its traceback moves to a later line.

- **Four animated walk-throughs show the work step by step.** *Agents at work* shows a part from
  a task to a pull request with `build-part` and with `build-reviewed`. *The security model* shows
  one tool call through the layers of control. *Typical use* shows a change of a source through
  `harness install` to the drift check at the next session start. A `WalkThrough` component draws
  each one from its data file `docs/figures/walkthrough-<name>.toml`: a title and a subtitle, boxes
  on a grid, dashed groups, and edges with right angles and labels. Each edge cites the
  `file:line` that states its step. A box of an agent or a skill takes its model and effort from
  the source's frontmatter and `examples/models.toml`, through `sources.ts`, which the call
  graphs also read; a box can show the effort of its spawn instead, which an entry of
  `calls.toml` must record, so the two critics of round 1 show `high`. The cards of one column
  have one width, and a walk-through is at most 765 px wide, as a call graph. The colour of a
  box says who acts: you and your session, an agent of each tier, a step with no agent, or a
  dashed outcome; a legend explains the colours. The animation is CSS in the figure's own
  `<style>`: the active box has a dark outline and the others fade, and a red token runs along
  each edge in 0.7 s; each step holds 1.5 s, and the animation loops. Under
  `prefers-reduced-motion` no animation runs, every box shows, and no token shows. With
  JavaScript on, play, pause and step buttons show under the figure. `docs:check` finds each
  walk-through by its title and checks each animated figure: its SVG parses as XML, it holds no
  `<script>`, no SMIL and no other host, it loops, it has the reduced-motion rules, its timing
  is 0.5–0.8 s per edge and at least 1.2 s per step, and it is at most 765 px wide. `harness test`
  names a box that shows no agent or skill of the repository, an effort that no spawn of
  `calls.toml` has, and a cited line that does not exist. The colour scan of
  `docs:check` also reads `docs/figures/`. The *Get started* action of the landing page links the
  *Introduction*, and `docs:check` fails when it links another page.
- **The `pre-push` hook scans the commits that a push brings to `main`**, `old..sha` as CI does,
  in place of the commits that no ref of `origin` holds. A commit that a branch on `origin`
  already held passed the hook unscanned: Unify part M pushed its branch first, and a home path
  that one of its commits added and the next removed reached `main` through the hook and was
  found only by CI. The history of `main` was rewritten to drop that commit.
- **The `pre-push` hook finds a Python of 3.11 or later under a versioned name.** It takes the
  first of `python3`, `python3.14`, `python3.13`, `python3.12` and `python3.11` that is 3.11 or
  later, for `harness leaks` and the suite, and still runs the suite on `python3.11` too. A
  Homebrew upgrade can drop the unversioned `python3` link, and the hook then refused every push
  to `main` because the system's `python3` is 3.9.
- **`harness install` merges the Claude Code settings, and `harness settings install` is gone.**
  `~/.claude/settings.json` is the first file of the Claude Code plan, before the other files
  of its layer, so a new deny rule is in place before the files that it protects. The merge
  replaces each of `permissions`, `hooks` and `sandbox` with the section of the settings template
  `settings/settings.proposal.json`, rendered with the profile, or removes the section when the
  template lacks it. Every other key keeps its value and its place. The indent of the live file
  is kept, and no character is escaped but a lone surrogate. A file whose owned sections equal
  the template's is left untouched. Otherwise the file keeps its mode, and the old file is kept
  as `settings.json.bak-<stamp>`. The backup of each file that `harness install` replaces, for
  every frontend, now keeps the mode of the file it copies. The dry run
  prints a `REPLACE` or `INSTALL` line, then the unified diff of the owned sections, and counts
  the change as one. A missing file is created with the three sections, indent 2 and mode 0644.
  The setup guide and the README no longer have the `echo '{}'` step. A file that cannot be
  merged (not UTF-8, not JSON, not a JSON object, an owned key whose value is not an object, a
  symlink, a directory, or unreadable) stops the install with exit 2 and one line that names
  the file and the reason, before any file of any frontend is written.
  `harness settings install`, with its flags `--proposal` and `--settings`, is removed. The
  verb `harness settings` keeps `surface`, `compare`, `selftest`, `twins` and `domains`. The
  warning of `harness install` that the settings would change is gone. Permission rules in other
  settings files (`settings.local.json` and the `.claude/settings.json` of the research root and
  its directories) now print in the output of `harness install`. A file that cannot be read as
  a settings file is a warning, not a traceback. A Plan file may carry a sixth element, text
  printed after the file's line when the file is a change. The undo of a settings change is
  `git revert <commit>` and `harness install --apply`. The flow figure and the docs no longer
  name the removed verb. The flow figure has a step card, *Merge the settings*, before
  *Write Claude Code*.

- **The call graphs are compact, and the flow figure shows the steps of `harness install`.** A
  call graph of *Agents at work* runs to the right when it fits the doc column, at most 765 px
  wide, so that the column draws it at a scale of 0.9 or more. Else it runs downwards, in rows of
  at most three boxes. The boxes of one column or row have the width of the widest box and share
  their left or top edge. `docs:check` names a call graph that is wider than 765 px, and a layer
  whose boxes differ in width or edge. *Every spawn* is the one exemption from the width rule: it
  has 16 boxes and 16 labelled edges, and it stays drawn to the right, 1171 px wide. In a graph
  that runs downwards, each label sits on a vertical segment of its own edge. `docs:check` names
  a label in every figure that is not on its own edge, that another edge passes through, or that
  overlaps another label. In the flow figure, `harness install` is a dashed group with a card for
  each of its steps, in the order in which `lib/harness/install.py` runs them, and its header is
  in the monospace font. `harness settings install` is below it. `docs:check` checks the cards
  and their order. The landing page says that your session keeps its context, not its room.

- **A new docs page, *An example tree*, describes the research tree of the overview figure.** It
  has one section for each of the six directories (library, knowledge, packages, experiments,
  projects and papers): what the directory holds, which agents, skills, rules, commands, git hooks,
  scripts and verbs serve it, each linked to its component section, and which profile key, verb or
  tree instruction names it. It ends with the profile values `repository_roots` and `tree_agents`
  of such a tree, and how to adapt them to another layout; it also says which verbs find their
  directories by a fixed name. The page is the last entry of *Getting started*, after *Tutorial*.
  The caption of the overview figure on the home page and on the *Introduction* links it.
  `docs/scripts/check-site.mjs` checks the new entry in the order of *Getting started*, and
  `docs/scripts/newcomer.mjs` checks the page as a newcomer page.

- **The newcomer pages: an introduction with a glossary, a setup guide that explains each step,
  and a guided tutorial.** The menu has *Home* as a headline of its own, then *Getting started*
  with *Introduction*, *Dependencies*, *Setup on macOS*, *Setup on Linux* and *Tutorial*; the
  *Setup* group goes, and *Daily use* is now *Typical use*. The new page *Introduction*
  (`concepts.md`) explains what a coding agent is, what a harness adds, the three layers (the
  harness, the profile and the tree instructions), the four layers of control around a tool call,
  and the division of work among agents, each with a note on how it carries to another
  language. It shows two new figures, drawn with the components and the style module of the
  figures, and the overview figure of the home page. Its glossary has one entry for each of 19
  terms. The setup guide for macOS says for each step what it does, why, and how to check it,
  marks what a reader who writes no Julia may skip, installs every required tool with `brew` and
  Julia with the installer of `juliaup`, and now makes the `repository_roots` directories,
  without which `harness leaks` stops. The Linux page gets its first step: the required tools
  with `apt-get`, and actionlint, fatou and Julia with their own installers; its other steps are
  still to come. The tutorial has eight steps, each with what you should see and what to do when
  it does not happen, and a track for a repository with no Julia package; its quoted outputs are
  the real texts of the hooks and verbs. *Typical use* links the tutorial in place of repeating
  it. On the newcomer pages, the first use of a glossary term links its entry, and no page holds
  a `file:line`: the call sites and version floors of *Dependencies* name the file without the
  line. A new check, `docs/scripts/newcomer.mjs` with its cases, enforces both and runs in
  `npm run docs:check`. `docs/scripts/check-site.mjs` now also checks that *Home* is a top-level
  link of the sidebar, that *Getting started* holds its five pages in this order, and that the
  Introduction has its three figures.

- **The figures of the site have a new design, and the home page is a landing page.** Vue
  components draw every figure as inline SVG at build time: cards with an icon, group panels with
  a coloured header band and a number badge, and thin right-angled arrows. One style module,
  `docs/.vitepress/theme/figures.css`, holds every colour of the figures for the light and the
  dark theme, the font, the corner radii and the line widths. The icons come from `lucide`, and
  the build inlines them. The home page is no longer a copy of the README: it has a hero with
  *Get started*, *Tutorial* and *GitHub*, six feature cards, the overview and the flow figure,
  and its own edit link, because the home layout has no doc footer. A change of the README no
  longer starts the docs workflow. In the flow figure, OpenCode and oh-my-pi are above Claude Code, and no arrows cross.
  The four call graphs of *Agents at work* keep their text and are laid out with `elkjs` at build
  time; a graph's block now holds `title:` and `desc:`. The README has no figure and links the
  site for them. `mermaid` and `vitepress-plugin-mermaid` leave `docs/package.json`, and
  `elkjs` 0.12.0 and `lucide` 1.55.0 join it. `npm run docs:check` finds the six figures by
  their title and checks their description, fails on an arrow that crosses another arrow, passes
  through a box or does not end on the box it names, on a figure colour with no dark value, and
  on a home page with no edit link; it checks the anchors and tables of the home page too; it runs the cases of
  `docs/scripts/figures.test.mjs` first.

- **The credentials of oh-my-pi are denied, and the main session keeps its prompt cache for one
  hour.** `~/.omp/agent/.env`, where oh-my-pi keeps its API keys, is in the `Read` denies, the
  sandbox's `denyRead` and `credentials.files` of the settings template, and so in the read
  denies of OpenCode and the path list of its guard. A `Read(**/.env)` rule matches relative to
  the working directory, so it did not cover a file in `~/.omp`. The template sets
  `promptCacheTtl` to `"1h"`, and enables the `cache-tax` mod of the `claude-code-mods`
  marketplace (`karanb192/claude-code-mods`), which keeps the cache warm during a break and shows
  the cost of a cold send. These three top-level keys are outside the sections that
  `harness settings install` merges, so they reach the live file by hand. `subagentPromptCacheTtl`
  stays unset, because it would apply to every subagent and override the agents' own choice: the
  frontmatter key `cacheTtl: 1h` gives `julia-test-runner`, `julia-pr-shepherd` and `ci-triage`,
  which wait on suites and CI, a one-hour cache. OpenCode and oh-my-pi drop the key.

- **A new README, and the dependencies move to their own page.** The README, and so the home page
  of the site, is now an overview for a reader who is new to the harness: what it is and for
  whom, two Mermaid figures (the harness around its three layers, and the flow from the sources
  through `harness install` to the frontends), the shortest installation on macOS in five steps,
  a first session in five steps that needs any git repository and no Julia, and one link to the
  site; it leaves the details to the pages that it links. The dependency tables are on the new
  page *Dependencies* (`docs/src/dependencies.md`), second in the sidebar under *Getting
  started*, in three tables: *Generic tools*, *Julia and its packages* and *Optional*, with the
  same 25 rows, and a paragraph on what a reader who writes no Julia loses without the Julia
  rows. The descriptions of `tools.md` are below the tables, and `tools.md` is gone, so a link
  to `/tools` now finds no page. The case of `harness test` that read the README's tables reads
  the tables of `dependencies.md` and checks both directions: every row has a heading on that
  page, and every name in a heading is a row. The site's title is "Research Harness", and
  `npm run docs:check` also finds the README's two figures on the home page and the
  dependencies page second in the sidebar.

- **A ruling that adds a branch to the code names the test that catches its removal.** The
  `advisor` writes the input, the assertion and the mutant as a `**Tests catch:**` sentence in its
  decision; the `arbitrator` puts them in *Next round* and adds the mutant to the list that must be
  CAUGHT. Without such a test, the mutant that deletes the branch survives, and the round that runs
  on the ruling fails on a missing test while the code is right.

- **The documentation site is built with VitePress, and its build needs no Julia.** The site is a
  plain VitePress project in `docs/`: `npm ci` and `npm run docs:build` build it, and
  `docs/package.json` pins `vitepress` 1.6.4, `vitepress-plugin-mermaid` 2.0.17, `mermaid`
  11.17.2, `smol-toml` and `yaml`, with a committed `docs/package-lock.json`. Documenter,
  Graphviz_jll, `docs/Project.toml`, `docs/make.jl`, `docs/figures/figures.jl` and the committed
  SVG figures are gone, and with them the workflow step that compared the figures. The call
  graphs of *Agents at work* are Mermaid diagrams that `docs/.vitepress/calls.mjs` writes at
  build time from `docs/figures/calls.toml`, the frontmatter of `agents/` and `skills/` and
  `examples/models.toml`, with the same text in each box as before; each has an accessible title
  and description, and its colours follow the site's light and dark theme. The home page
  includes the README. The `@ref` links of the pages are plain Markdown links to a page and a
  heading. A new check, `npm run docs:check`, finds every page of the menu in the sidebar, every
  linked heading, the table rows of each page and the four call graphs. The docs workflow
  builds the site on Node.js 24, runs the check, and on a push to `main` deploys the site to
  `gh-pages` with a `.nojekyll`, at the same address. A page's URL loses its trailing slash:
  `/tutorial/` is now `/tutorial`.

- **The documentation site shows who spawns whom.** The new page *Agents at work*
  (`docs/src/agents-at-work.md`, under *Background*) has four call graphs: the `build-part`
  loop, the `build-reviewed` loop, the `julia-pr-shepherd` chain and every spawn. Each box shows
  the name, the model (for an agent the default of `examples/models.toml`, for a skill the
  session's model) and the effort; an arrow shows where a
  caller sets another effort. The arrows come from one file, `docs/figures/calls.toml`, one entry
  for each spawn with the `file:line` that spawns; new cases of `harness test` check that each
  entry names agents and skills that exist, that its line names the callee, and that every
  source with the tool `agent`, `build-part` and `build-reviewed` spawns at least once.
  `docs/make.jl` draws the figures with Graphviz_jll (pinned to 15.1.0) into
  `docs/src/assets/figures/`, where they are committed, and the docs workflow fails when the
  build changes one. It also runs on a change of `agents/`, `skills/` or `examples/models.toml`,
  and a local build no longer calls `deploydocs`, so it prints no warning.

- **`harness leaks` allows the host of the repository's GitHub Pages site, and the README links
  the site.** Beside the repository's own `owner/name`, the check now removes `owner.github.io`
  from a line before it searches for the names of the research tree, so the URL of the
  documentation site is no hit. Three new cases show it: the site URL and the bare host pass,
  and `owner.github.com` is still a hit. The README has a documentation badge under its title,
  and its *Documentation* section names the site.

- **The documentation site has a tutorial for a new user.** `docs/src/tutorial.md` explains the
  words that the other pages use, from a session and its context to a skill, a sub-agent and a
  hook, and then walks through one Claude Code session: the install and its check, the start of
  a session and the drift warning, tool calls and permission prompts, a guard hook that refuses a
  shell edit, a skill that loads, a sub-agent that runs the tests, and a correction that lasts.
  It follows the home page in the navigation, and the README links it first.

- **The documentation site describes every component.** Ten pages in `docs/src/components/`
  cover the agents, skills, commands, rules and the core instruction file, guard hooks, git
  hooks and workflow templates, scripts, adapters, the modules of the `harness` command, and the
  jobs and configuration files: one section for each component, which says what it does, who
  calls it, what it reads and changes, and its limits. The new module `lib/harness/docs.py` keeps
  them complete: its cases in `harness test` fail when a component has no section, when a section
  names something that is no component, and when a tool of the README's dependency tables has no
  section in `tools.md`. The README and `docs/src/development.md` link the pages and describe the
  check.

- **The documentation is a Documenter site on GitHub Pages.** The pages move from `docs/` to
  `docs/src/`, and `docs/make.jl` builds them; its home page is the README, so the README stays
  the one source of that text. The new workflow `.github/workflows/docs.yml` builds the site on a
  pull request that changes the README or `docs/`, and Documenter fails the build on a broken
  local link. A push to `main` deploys the site to `gh-pages`. The README names each page by its
  title. Three links from a page to the README now go to the README on
  GitHub, because a link out of `docs/src/` fails the build. A link to a section of another page
  is an `@ref` to its heading, which the build checks; Documenter's anchors differ from GitHub's,
  so a URL fragment cannot serve both. `docs/src/development.md` says how to
  build the site locally. `docs/Manifest.toml` is not tracked.

- **The README's dependency tables say what each tool is used for.** The column `needed by`
  listed the `file:line` of each call, which told a reader where a tool is called but not why.
  The column `used for` now gives one plain sentence per tool, and for an optional tool also what
  stops without it. The 55 call sites move, unchanged, into a *Call sites* paragraph at the end of
  each section of `docs/tools.md`. The minimum column is unchanged. No code changes.

- **The settings template no longer grants one organisation's documentation host.** Its
  `WebFetch` grant and its sandbox host leave `settings/settings.proposal.json`; a user who needs
  such a host lists it in the profile's `extra_domain`. A comment in `adapters/opencode/plugins/env.ts` no longer names an
  institution's GitLab host.

- **`docs/` has a page for the setup on macOS, the daily use, the security model and the
  profile.** `docs/setup-macos.md` gives each step from the dependencies to the check that the
  install worked: the clone, the profile and the model tables from `examples/`, the tree
  instructions, the two directories that `harness install` needs on a new machine,
  `harness install --apply`, `harness settings install --apply`, the pre-push hook, and a short
  section each on what the install writes for OpenCode and oh-my-pi. `docs/setup-linux.md` says
  that the Linux setup is coming. `docs/daily-use.md` covers a change of a source or of the
  settings, the drift warning at session start, the leak check before a push, the five verbs for
  the whole research tree and `harness skill-triggers`. `docs/security.md` has a table of the
  mechanisms, each with what it stops, what it does not stop and the Claude Code version whose
  behaviour it states, then the limits, a check for a change of the settings, and a section on
  the outer sandbox, which is coming. `docs/profile.md` names each key of the profile and each
  table of the model tables, and the verbs that read it. `docs/architecture.md` has two new
  sections before the moved text: the three layers (the harness, the profile and the tree
  instructions) and the state in `~/.claude`. The README's *Documentation* links the five new
  pages. The README's *Installation* and `docs/setup-macos.md` use the checkout
  `~/Research/Harness`, say that the profile key `harness` holds its absolute path, and add the
  steps that a new machine needs before the first install: the values of the profile, the
  directories that the profile names, `~/.claude/skills/`, `~/.config/opencode/` and an empty
  `~/.claude/settings.json`. Without them, `harness install` and `harness settings install` exit
  2 on a new `HOME`. No code changes.

- **The README describes the features, the installation, the basic usage and the dependencies;
  the technical detail moves to `docs/`.** The README has the sections *Installation*, with the
  steps from a clone to the first `harness install --apply` and `harness settings install
  --apply` on macOS, *Basic usage*, with the daily verbs `install`, `test`, `leaks` and
  `settings`, *Dependencies*, unchanged, and *Documentation*, which links each page of `docs/`.
  `docs/harness-command.md` takes the verb contract, the profile and model flags, the verb table
  and the Julia environment; `docs/architecture.md` the Claude Code layer and its stamp, the
  neutral vocabulary, the OpenCode and oh-my-pi adapters and the layout; `docs/development.md`
  the tests, the pre-push hook, the leak checks and CI. The moved text keeps its wording; the references "the contract above" and "Put `bin/` on the `PATH`:"
  that cross a page become links. The new text on these pages is navigation only: the page
  titles *Architecture* and *Development*, the section headings *The Claude Code layer*, *The
  OpenCode and oh-my-pi adapters*, *The Julia environment*, *The pre-push hook* and *CI*, and one
  sentence in `docs/harness-command.md` that links `docs/development.md` for the cases of
  `harness test` and `docs/architecture.md` for the Claude Code layer. No code changes.

- **The README lists the dependencies, and `docs/tools.md` describes each one.** The new section
  *Dependencies* has two tables. *Required* holds the 17 tools that a verb, a hook, the pre-push
  gate, CI or an installed git hook calls: Python, git, gh, gitleaks, Julia, the six Julia
  packages of `Project.toml`, Node.js, shellcheck, actionlint, `timeout`, fatou and rsync.
  *Optional* holds the 8 tools that serve one frontend or one job: Claude Code, OpenCode,
  oh-my-pi, RTK, Kaimon, jq, juliaup and iTerm2. Each row names its callers as `file:line` or a
  CI job. Its minimum is a floor with its source (the check in the code, the CI pin, `[compat]`
  or a release note), or the version that the harness is tested with on the author's machine.
  A sentence under the tables names the system tools that the tables leave out. `docs/tools.md`
  has one section per tool, and one section for the six Julia packages: what the tool does,
  what the harness uses it for, and why the harness needs it. The README's section *Tests* no
  longer says that gitleaks 8.21 is the first release with the `git` and `dir` commands: 8.19
  added them, and 8.21 added several allowlists per rule, which keeps the floor at 8.21. No code
  changes.

- **The descriptions of `julia-surgical-fix`, `math-verify`, `julia-structure` and
  `julia-package-audit` ask for a load before the code is read.** In the full routing run they
  loaded on 0, 1, 2 and 3 of 10 `load` queries, and every miss was a session that loaded no
  skill. Each new description says what the skill does, asks for a load first on any request of
  its kind, even a one-line one, lists the words such a request uses, and names its neighbours
  last, in the form that lifted `julia-performance` from 4 to 7 of 10. None shares a run of 5
  words with any query, `load` or `near`, of `tests/skill-triggers/`. `julia-surgical-fix` no
  longer names the agents that load it: they load it through their `skills:` frontmatter, so the
  sentence routed nothing. The skills' bodies and the query files are unchanged.

- **The leak checks also read the commit messages.** gitleaks 8.30.1 `git` reads no commit
  message: on a fixture whose only commit message held a synthetic `ghp_` token and a home path,
  it scanned 13 bytes and exited 0, while the same strings in a file gave 2 findings. So the
  pre-push hook now pipes the messages of the commits that a push sends (`git log --no-walk
  --format=%B`, in the checkout) into `gitleaks stdin` with the same flags, after `gitleaks git`;
  a hit refuses the push, and so does any status but 0 or 1. CI's step *gitleaks over the pushed
  range* pipes `git log --format=%B "$range"` into `gitleaks stdin`, under `set -o pipefail`.
  `harness leaks --commits FILE` also searches the message of each listed commit (`git show -s
  --format=%B`, subject, body and trailers) for the leak strings and the tree names, the own
  `owner/name` allowed, and prints a hit as `<sha12> message:<n>`, `n` from 1. The author and
  committer, a tag message and `git notes` are not searched. 9 new `harness test` cases on the
  fixture repository: a leak string in a body at `message:3`, a tree name in a subject at
  `message:1`, the own `owner/name`, a clean commit, an empty message, a message that is not
  UTF-8, a line with a leak string and a tree name, a merge's message and a SHA listed twice; the
  `harness leaks` run over every commit prints the message hit. The fixture's other commits now
  carry the message `change`, not their file name, so that a message adds no hit to their cases.

- **The description of `julia-performance` asks for a load before the code is read.** Under the
  3-message rule it loaded on 4 of 10 `load` queries, and most of the misses nearly repeated a
  phrase of its `Triggers on:` list. The new description says what the skill does, asks for a
  load first on any question about the speed, memory or inference of Julia code, even a one-line
  one, lists the words such a question uses, and names `julia-package-audit` last. It shares no
  run of 5 words with a `load` query. The skill's body and the query files are unchanged.

- **`run-tests.jl <package> --jobs <n> <selection>` runs the selected test files in n worker
  processes.** Opt-in; without `--jobs`, and with `--jobs 1`, a run is one process as before. It
  works for a named selection, a group, `affected`, and `full`, where it runs the files of
  `Pkg.test()` (the groups of an empty `ARGS`) through `TestEnv` in place of `Pkg.test()`, and
  so refuses a layout outside the convention. Each worker takes the next file that no worker has
  taken, in the order of `runtests.jl`, so each file runs once, in its own module under a
  `@testset` of its label; the workers use the same `--check-bounds` and so the same precompile
  images, and resolve the test environment one at a time. The run passes, and exits 0, where
  every worker passes; else it fails and exits 1. The log holds each worker's output under a
  line that names it, each file is announced as `worker <k>: test/<path>`, and the times file
  has a fourth column, `worker <k>`. A `core` run with `--jobs` above 1 prints no D6 verdict and
  says why in one line: a file's time in a worker is not its cold time in the order of
  `runtests.jl`. A count that is not a whole number of 1 or more exits 2. The workers' drivers,
  logs, times files and claims are in a directory of the run's own, removed after it. A claim
  that fails for another reason than a file already taken stops its worker. `run-tests-test.jl`
  covers it with ten new test sets; `rules/julia-tests.md` names the form. No `CI.yml` changes.

- **`harness skill-triggers` counts a `Skill` call in the first 3 assistant messages, not only in
  the first.** A recorded session read `Tasks/CLAUDE.md` first and loaded `build-part` in its
  second message; the first-message rule counted it as a miss. Each session is `claude -p --verbose
  --output-format stream-json --max-turns 3 --disallowedTools Edit Write NotebookEdit Agent Bash`,
  so it can read but runs no command in the research root. The verdict groups the top-level
  assistant events by `message.id` and takes the skill of the first `Skill` call in the first 3
  groups; a subagent's call, with a `parent_tool_use_id`, never counts. `--skill <name>`, which
  can repeat, limits the dry run and `--apply` to those skills' query files, and a name with no
  file exits 2. The frontmatter check refuses a `SKILL.md` whose `description` has more than
  1,024 characters or holds `<` or `>`, naming the file and the rule; `harness install` and
  `harness test` read every skill through it. An agent's description is not checked. 28 new
  `harness test` cases, with no API call: two fixtures recorded from Claude Code 2.1.295 sessions
  on `sonnet` with `--max-turns 3`, private content stripped (`read-then-skill`, a `Read` and then
  `Skill` in the second message; `read-read-read`, no `Skill`), seven synthetic streams (a `Skill`
  call in message 3 and in message 4, a message in two events, two `Skill` calls, two with a
  subagent's call, a `success` end after 2 messages), the dry run and `--apply` with `--skill`,
  and the description rule at 1,024 and 1,025 characters and with `<` or `>`, through
  `parse_file` and through the install's `render_source`. The hand-written `skill-second-message`
  fixture now loads `build-part`. The query files are unchanged.

- **oh-my-pi runs `rm-scope.py`, and refuses an edit that the settings template asks for (K12
  closed).** The guard extension `adapters/omp/guards.ts` runs four guard scripts on each `bash`
  call, `rm-scope.py` last: a recursive `rm` outside the scratch zones is refused with its
  message, and a `git rm` outside a worktree, its "ask", is refused with the instruction to ask
  the user in chat. The template has no recursive-`rm` deny and allows `git rm *`, so before
  this neither had a gate under oh-my-pi. The path list `extensions/guard-paths.json` holds a
  third key, `ask`: the template's `Edit` and `Write` asks, rendered as the `edit` list is. The
  extension checks each path of an `edit` or `write` call against the `edit` list first and the
  `ask` list after it, and refuses a match of `ask` with the instruction to ask the user in chat;
  a path in both lists gets the deny text. An `ask` that is missing or not a list of strings
  blocks every `edit` and `write` call. K12 recorded that these four asks (`.githooks/**`,
  `.github/workflows/**`, `~/.claude/skills/**`, `~/.claude/workflows/**`) reached no gate under
  oh-my-pi; it leaves `KNOWN_ISSUES.md`. OpenCode's `guard-paths.json` gets no `ask` key: its
  `edit` asks are rules of `opencode.jsonc`. The comment of `guards.ts` no longer says that
  oh-my-pi runs only inside the sandbox launcher, which does not exist yet; oh-my-pi is not used
  before it does. 17 new `hooks/probe.py` cases (464 in all).

- **The settings template drops two stale `git -C` asks.** `Bash(git -C * rebase *)` goes, as
  `git rebase *` is allowed; `Bash(git -C * merge *)` becomes the nine `git -C *` forms of the
  plain `merge` asks: `--no-ff`, `--squash`, `--no-commit` and `-m`, each in two positions, and
  `--abort`. The permission block of `adapters/opencode/opencode.jsonc` is regenerated, and
  oh-my-pi's `bash.patterns` follow the template at the next `harness install`. Claude
  Code's dialogs do not change, since no `allow` covers a `git -C` merge or rebase.

- **The OpenCode plugins run under OpenCode v2, and the guard plugin fails closed.** OpenCode v2
  loads no v1 plugin, so `guards.ts`, `rtk.ts` and `env.ts` of `adapters/opencode/plugins/` were
  off in every v2 session. Each now has the v2 form: a default export `{id, setup(ctx)}`, with the
  ids `research-harness.guards`, `research-harness.rtk` and `research-harness.env`, and no import;
  the Node built-ins come from `process.getBuiltinModule`. The guard and the rtk rewrite hook the
  tool registry's `execute.before` and act on the `shell` tool, which v2 names `shell`, not `bash`;
  the rewrite assigns `event.input.command`. `env.ts` sets `JULIA_PKG_USE_CLI_GIT=true` in the
  shell's `create.before`. The checks, the rewrite and the variable are those of v1. The guard
  plugin now **fails closed**: a guard script that cannot start, exits with a status other than 0
  or 2, prints output that is not JSON, or does not answer within 10 s refuses the command, with a
  reason that names `research-harness.guards`; under v1 such a failure let the command run. A
  missing or malformed `guard-paths.json` beside the plugin refuses every `shell` call (one in
  `$OPENCODE_CONFIG_DIR` that is not JSON is ignored, as under v1, K26), and `setup` never
  throws, so the plugin still loads. A guard's `ask` stays a refusal, and the path guard keeps its
  text check, which a relative path or a path the command builds at run time passes. The working
  directory of a call without `workdir` is the session's, `ctx.location.directory`.
  `hooks/probe.py` gets an OpenCode driver: it loads each plugin under `node` with a stub context,
  and 38 cases (502 in all) check the v2 form, the guard's refusals, asks and passes, the working directory
  that the guard scripts get, the fail-closed cases, the rewrite and the environment. No case
  reaches the `process.cwd()` fallback or a `deny` decision (K29, K30). `OPENCODE-DELTA.md` names
  the `shell` tool and the fail-closed rule. The live probe under `opencode run` is the user's,
  after `harness install --apply`.

- **A push to `main` runs two leak checks before the suite, and CI runs gitleaks on every push
  and pull request.** The pre-push hook runs `gitleaks git` over the commits that the push sends
  (`git rev-list <sha> --not --remotes=origin`, in the checkout), `gitleaks dir` over the clone
  at the pushed SHA, and `harness leaks --commits` in the clone, whose `origin` URL it sets to the
  checkout's so that the real `owner/name` stays allowed. gitleaks finds tokens, keys and home
  paths: `.gitleaks.toml` extends the default rules with one rule, `home-path`, that allows only
  `/Users/me` and `/home/example`. `harness leaks` finds the profile's `leak` strings and the tree
  names. Each gitleaks call passes `--redact` and `--ignore-gitleaks-allow`. Any hit refuses the
  push with one line that names the check. The gate fails closed: no `gitleaks` on `PATH`, a
  version below 8.21 or one the hook cannot read, no profile, an empty `leak` list, or a check
  that exits with another status than 0 or 1 each refuse the push; none is a skip. 8.21 is the
  first gitleaks with the `git` and `dir` commands (8.19) and `[[rules.allowlists]]` (8.21),
  read from its release notes; the plan's figure was 8.25. **Run `brew install gitleaks` on each
  machine before you pull this, or every push to `main` is refused.**

  `harness leaks --commits FILE` reads one SHA per line and also searches the paths and the lines
  that each commit adds (`git show --format= --text -U0`, binary files included), so a leak that
  a later commit removes or renames away is still a hit; a line that is no SHA exits 2. Fifteen
  new `harness test` cases build a fixture repository, two of them through `harness leaks`
  itself. The `leaks` job of `test.yml` installs the pinned gitleaks 8.30.1
  tarball by its SHA256. A canary step requires gitleaks to find a synthetic token and a
  synthetic home path, built at run time, and the token to be absent from the log. Then the job
  scans the pushed range (`before..sha`; for a new branch `origin/main..sha`, for a new `main` the
  whole history; for a pull request `base..head`), the checkout, and the templates rendered with
  `examples/profile.toml`.

- **The deny lists no longer name `~/.config/tokens`.** The user has moved the directory to
  `~/.config/api-keys`, so the five entries for the old path are gone: the settings template's
  `Read` deny, `denyRead` entry and `credentials.files` entry, and the `{home}/.config/tokens/**`
  line of `adapters/opencode/opencode.jsonc` and `plugins/guard-paths.json`. Each entry for
  `~/.config/api-keys` stays.

- **The deny lists also refuse `~/.config/api-keys`, the new name of `~/.config/tokens`.** The
  settings template denies it in `permissions.deny` (`Read`), in `sandbox.filesystem.denyRead` and
  in `sandbox.credentials.files`, one entry directly after each `tokens` entry; the OpenCode
  `opencode.jsonc` and `plugins/guard-paths.json`, and with it the oh-my-pi
  `extensions/guard-paths.json`, deny `{home}/.config/api-keys/**` beside the old path. Both paths
  stay denied until the user has moved the directory, so no session can read the keys at any
  moment of the move; a later change drops the old path. The draft profile's `gwdg` provider
  reads its key from `{file:~/.config/api-keys/gwdg-token}`: the private profile needs the same
  one-line change before `harness install --apply`.

- **`harness skill-triggers` tests whether each skill loads on the queries that should load it.**
  `tests/skill-triggers/<skill>.toml` holds, for each of the 10 skills that the model can invoke,
  10 `load` queries and 5 `near` queries that belong to a neighbouring skill or to none; for
  `wait-what` and `which-model`, whose model invocation is off, one `near` query. The queries are
  written as a user types them, in English or German, and never name the skill. The dry run
  lists the counts and the 152 sessions that an `--apply` starts at least, and exits 1.
  `--apply --model <alias>` runs each query as one `claude -p --verbose --output-format
  stream-json` session in the research root; there is no default model, and `--apply` without
  `--model` exits 2. The session's turns and tools, and the rule for when a query loads a skill,
  are in the entry above. A query that fails its expectation runs twice more and the
  majority counts; a session that errors or times out after 120 s is `UNKNOWN` and runs once
  more. A skill passes with at least 8 of 10 loads and at most 1 of 5 false loads. The verb
  prints a row per skill and the tokens and cost, writes the table and every query's verdicts to
  `.scratch/skill-triggers/<date>-<model>.md` below the research root, and exits 0 only when every
  skill passes and no session gave `UNKNOWN` twice; the row counts those queries. A query file
  that cannot be read, is not TOML, or has a `near` entry that names its own skill or a value
  that is not a skill name exits 2. Every session costs tokens. 68 new `harness test` cases run
  with no API call: the parser on the repository's files and on 19 refusals; the verdict on 11
  `stream-json` fixtures and on 4 malformed streams. Five fixtures are recorded from Claude Code
  2.1.295 sessions on `sonnet` with `--max-turns 1`, their private content stripped: a `Skill`
  call, a `Skill` call and a `Bash` call in one message, a text answer, a thinking block and a
  text, and two `Read` calls. A session that ends on a tool call under `--max-turns 1` reports
  `error_max_turns` with `is_error: true`, which is no error here. Six fixtures are written by
  hand for the shapes a session does not give on demand: three errors, a `Skill` call after
  another tool, one in a second message, and two in one message. The other cases test the
  majority, the pass rule at its bounds, and `--apply` on a fake `claude`. The live run and its
  table are not part of this change.

- **The committed `opencode.jsonc` denies an edit of the installed `build-reviewed` skill**, as
  the settings template does since `27f64d9`; `harness permissions --apply` regenerated it. The
  install no longer warns that the file is not what the template gives. Closes K24.

- **`harness install` no longer warns about `OPENCODE_DISABLE_CLAUDE_CODE_PROMPT` or
  `OPENCODE_DISABLE_CLAUDE_CODE`.** OpenCode v2 (2.0.25) has neither variable and reads no
  `CLAUDE.md` at all: its instruction files are `AGENTS.md` in its configuration directory and
  `AGENTS.md` from the working directory up to the project root. The warning therefore told the
  user that a variable stops files that v2 never loads. Its 23 `harness test` cases go with it.

- **`harness install --apply` names the frontends to restart, and only those.** After the count
  line it prints one line for each frontend whose files or steps changed something in that run,
  from the adapter's `RESTART`: Claude Code, OpenCode, oh-my-pi, in that order. An adapter with
  no `RESTART` exits 2 when it loads, as one with no `plan` does. A dry run, an `--apply` with no
  change, a change of the Julia environment alone, and a file that the install refuses print
  none. The OpenCode text that followed every apply with a change, also one that changed only
  `~/.claude`, is gone: its smoke checks were OpenCode v1 commands (`--variant`, `opencode debug
  skill`), and its `~/.zshrc` steps were personal. The warning that
  `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS` is not 1 is gone too: OpenCode v2 has no such variable.
  Nine new `harness test` cases pin the restart lines, and one more the exit 2 of an adapter with
  no `RESTART`. The nine also catch three mutants of K17: no restart text after an `--apply`, no
  backup of `opencode.jsonc`, and a refusal that does not exit 2; K17 keeps the fourth, the
  templates of `harness leaks`.

- **`julia-critic-high` is gone; `build-part` spawns every critic as `julia-critic`.** Claude
  Code's `Agent` tool takes `effort` per spawn (2.1.293 and later), so a round-1 critic gets
  `effort: "high"` on its `Agent` call, and a verify critic gets none and runs at its
  frontmatter's `medium`. The repository has 20 agents. The OpenCode council of
  `examples/models.toml` is keyed on `julia-critic`, and under OpenCode critic `1a` runs at
  `julia-critic`'s variant, because the `task` tool takes no effort. **The private `models.toml`
  needs an edit before the next install:** rename the `[opencode.councils]` key
  `julia-critic-high` to `julia-critic`, and delete the `julia-critic-high` line of
  `[opencode.variants]`; a council key that names no agent exits 2. The install reports the
  installed `julia-critic-high.md` of Claude Code, OpenCode and oh-my-pi as `EXTRA`, each with
  its `rm` command.

- **The canonical `CI.yml` takes the coverage from `Julia 1` on ubuntu, not from `min`**, and its
  test matrix saves the Julia cache only from a job that succeeds (`save-always: false`). The
  instrumented job is the slowest of the matrix, and `min` is the slowest Julia. A cancelled or
  failed job saved a partial cache, which the next run of the branch restored and then
  precompiled some 300 packages again. The job names, and so the required checks, do not change.
  The header names the floors 1.10, 1.11 and 1.12.

- **A part of a task file is built at one of three levels**, chosen by its `tier` cell.
  `build` keeps the full builder-critic loop of `build-part`. The new `reviewed` runs the new
  `build-reviewed` skill: one `part-builder`, one blind `part-critic` at medium effort that blocks
  only on a failure inside a clause's domain, one fix round by the same builder, and the
  dispatching session's own check and read before the finish; a second FAIL goes to the user, and
  no advisor or arbitrator runs. The new `direct` is not a loop: the main session or a workflow
  makes the change, and the commands of the *Done when* check it. The two agents carry no
  language protocol: the plan's §V and §L name the gate. `plan-parts` names when each tier fits,
  and `build-part` hands a `reviewed` or `direct` part on. The settings template denies `Edit` of
  the installed `build-reviewed` skill (round sixty-one).

- **The agents and skills name no frontend in `model:` and `tools:`.** `model:` names a tier,
  `large`, `medium` or `small`, and `tools:` the neutral tools `read`, `edit`, `write`, `grep`,
  `glob`, `shell`, `agent`, `web_search`, `web_fetch` and `mcp/kaimon/<tool>`; README.md has the
  table of each frontend's names. Each adapter maps them. The Claude Code layer copies an agent or
  a skill with the value of `model:` and each `tools:` item rewritten in place, the model from a
  new `[claude]` table of `models.toml`. `[opencode.models]` and `[omp]` are keyed by the tiers;
  oh-my-pi keeps the roles `opus`, `sonnet` and `haiku` of `modelRoles`, so an agent still names
  `@opus`, and its default is the `medium` model. The installed agents and skills of all three
  frontends keep their bytes; two fixtures in `adapters/claude/fixtures/` pin the Claude Code
  render of `julia-builder` and `literature-scout`. A source with another `model:` or `tools:`
  value, a `mcp/kaimon/*` wildcard, a `models.toml` without `[claude]`, a `[claude]` model that
  is not a letter followed by letters, digits and `. _ - [ ]`, or that YAML reads as a boolean or
  null (`true`, `no`, `null`, ...), exit 2, and so does a table of the tiers with an old key. One
  refusal names every old key of every table and a missing `[claude]`, so the user fixes the file
  in one pass. The Claude Code layer writes the model unquoted into the YAML frontmatter.
  **The private `models.toml` needs an edit before the next install:**
  rename `opus`, `sonnet` and `haiku` to `large`, `medium` and `small` in `[opencode.models]` and
  `[omp]`, and add `[claude]` as `examples/models.toml` shows it. The stamp of the Claude Code
  layer and the `SessionStart` hook digest the source bytes, so an edit of `[claude]` is no drift.
  The body of `build-part` names its frontmatter as `model: medium`.

- OpenCode and oh-my-pi drop the rules whose cause is Claude Code's permission matcher, not only
  those whose cause is its sandbox. The override in their global `AGENTS.md` and in each rendered
  agent names both causes, and the oh-my-pi agents get it in their `bash` rule, where they had
  none. The lifted rules are named: a `git` alone on its line, no `cd … &&`, no `git -C`, no `$?`,
  and a failed `ps` read as a refusal; the `ps` rule moves from `RTK.md` to the Claude Code
  `CLAUDE.md`. Four statements were wrong for these frontends and are corrected. OpenCode's RTK
  plugin calls `rtk hook check`, which rewrites the first command of a pipeline, so
  `grep … | cat` stays capped there; `RTK.md` scopes its pipeline facts to Claude Code, and
  `OPENCODE-DELTA.md` names the `grep` tool for a whole search. oh-my-pi rewrites nothing through
  RTK. In oh-my-pi a compound command and a `git -C` still ask, because an `allow` pattern matches
  only a whole command. OpenCode's guard plugin runs four scripts, `rm-scope.py` among them; the
  `--auto` example names `gh release create`, because `git push --force` is a deny; and an
  OpenCode agent that makes its own worktree passes it as `workdir`, as the delta says, not
  `cd <worktree> &&`.

- The skills follow Anthropic's skill guide and its authoring best practices on two points. Each
  skill file of more than 100 lines opens with a **Contents** list of its sections, after the
  opening paragraphs, so that a reader that reads only the head of a file sees its whole scope:
  `build-part` (`SKILL.md`, `edges.md`), `plan-parts`, `julia-release`, `julia-performance`,
  `julia-package-audit`, `julia-structure` and `julia-surgical-fix`; `evidence.md` had one. The
  `build-part` description was 1,267 characters, over the 1,024 that the Agent Skills standard
  allows; it is 1,022, and it no longer names the models, the efforts or `julia-critic-high`.

- The builder-critic loop stops after round 2 and asks a new agent, `arbitrator`, how to go on.
  In the loop records of eleven task files, a loop of three or more rounds kept one cause through
  its rounds. Either the code copied another tool's reading and each round found a neighbour
  input, or each fix made the next defect, or a rule was undecided. A third round of the same
  kind did not close it; a change of design, a decision or a scope cut did. `arbitrator` (opus,
  high effort) reads the whole loop: the first design, every critic's and every builder's report,
  every fix diff and the suite runs. It gives each blocking defect a cause, measures progress
  round by round, and returns one move: `continue`, `redesign`, `decide`, `test round`,
  `fresh build`, `rerun`, `known issue` or `park`. `build-part` spawns it on four triggers:
  - the part's second critic FAIL: verify 2, or a later verify round after a PASS reopened the
    loop;
  - a finish builder that stops to ask for a code change after a PASS;
  - a `spec` defect that turns on a rule outside the part, which the plan's other parts read too;
  - a blocked loop, for the recommendation to the user.

  Another round runs only on its ruling, and a FAIL of that round blocks the part. It parks what
  only the user decides — a critic's counterexample accepted as a limit of the rule counts as a
  weaker *Done when* — and names the move it recommends and the fallback on a `Recommends:` line.
  A replay on three recorded loops matched the move that ended O2 and the kind of move of the
  other two. A round whose
  every blocking defect is `harness` does not count. `julia-critic` and `julia-critic-high` tag
  each blocking defect with its cause: `wrong result`, `evidence`, `spec`, `fix regression`,
  `neighbour` or `harness`. `edges.md` gains the kind *A part that predicts what another tool
  reads or does*: its design is fail-closed or canonical re-emission, decided before the build,
  and `plan-parts` points to it. The agent pins of `harness test` count 19 agents.

- The frontend code leaves `lib/harness/` for one adapter per frontend:
  `adapters/claude/adapter.py`, `adapters/opencode/adapter.py` and `adapters/omp/adapter.py`.
  The OpenCode fixtures move to `adapters/opencode/fixtures/`. `lib/harness/frontends.py` names
  the frontends `claude`, `opencode` and `omp` and loads each adapter by path. An adapter that
  fails to load, or that lacks `NAME`, `TEMPLATES`, `register`, `plan` or `selftest`, makes
  every `harness` verb exit 2 before it runs, with the adapter's path, and its line and the
  exception's last line where it failed. The shared part of `harness install` stays in
  `lib/harness/install.py`, and the neutral directories sit in `lib/harness/sources.py`.
  `adapters/claude/adapter.py` and `adapters/claude/fixtures/` are not installed. The stamp
  records them as not installed, and the hook `install-drift.py` skips every file below a
  top-level name that the stamp records; so the installed stamp and `hooks/install-drift.py`
  change, and the `SessionStart` hook warns until the next `harness install --apply`. The other
  installed bytes do not change. `harness install` no longer prints its head (the `source:`,
  `destination:` and `oh-my-pi:` lines and the blank line after them), and it prints its
  warnings before the skill links, so a dry run whose skill links exit 2 still shows them. The
  help of `install` is "install the configuration of each frontend", and that of `--force`
  "replace a file that the install refuses to replace". The other output of `harness install`,
  `harness permissions`, `harness settings install`, `harness settings selftest`, `harness
  trust`, `harness render` and `harness --help`, dry and sorted, is unchanged. `harness test`
  labels the install cases with their adapter (`claude:`, `opencode:`, `omp:`). The pre-push
  hook and CI compile `adapters/`.

- The sources leave the frontend directories. `claude/agents/`, `claude/skills/`,
  `claude/rules/`, `claude/instructions/` and `claude/commands/` are the neutral directories
  `agents/`, `skills/`, `rules/`, `instructions/` and `commands/` at the top of the repository;
  `CLAUDE.md`, `RTK.md` and `statusline-command.sh` are in `adapters/claude/`; `opencode/` is
  `adapters/opencode/` and `omp/` is `adapters/omp/`, each with the same relative paths. Every
  installed path stays.
  `harness install` reads the Claude Code layer from the five neutral directories, each at its
  own path below `~/.claude/`, from `adapters/claude/` at the top of `~/.claude/`, then from
  `hooks/` and the tree instructions; the stamp names these sources, so the `SessionStart` hook
  warns until the next `harness install --apply`. The OpenCode-only `edit` ask on the
  repository's OpenCode sources is `{harness}/adapters/opencode/**`. The generated-by comment of
  an oh-my-pi agent names `agents/<name>.md`. `harness install` exits 2, before anything is
  written, on a file of `adapters/claude/` below `agents/`, `skills/`, `rules/`,
  `instructions/`, `commands/` or `hooks/` (compared with case and Unicode form folded): those
  installed paths have their sources only in the neutral directories and `hooks/`, and OpenCode
  and oh-my-pi render their agents from `agents/` alone. A new case checks that each `@` import
  of `CLAUDE.md` has a source in the plan.

- `rules/changelog.md`: the rule "a changelog is never corrected" starts at the release, not
  at the merge. A merged entry in `[Unreleased]` may be corrected until it is true for its release.

- `test-layout.jl` and `run-tests.jl` know a sixth test group, `doctests`. D9 requires
  `test/quality/doctests.jl` in `doctests`, and reports it in any other group, `slow` included,
  with the group it is in; a file other than `test/quality/doctests.jl` in `doctests` is a D9
  violation. The `GROUPS` line does not change, so empty `ARGS` runs `core` and `slow`, and the
  group `doctests` runs only when it is named; the CI Doctests job calls `doctest` itself.
  `run-tests.jl <repo> doctests` runs the group, and `affected`, which selects from `core` alone,
  never selects it. `rules/julia-tests.md` names the six groups and the command for a doctest
  change.
- D3 in `test-layout.jl` reports a test file at the top level of `test/` that has no
  `src/<name>.jl` of the same name, compared with case, listed or not; a repository with no
  `src/` is exempt, as from the directory rule of D3. `rules/julia-tests.md` states the rule.
- `test-layout.jl --check` prints nothing on the 43 repositories with tests at their
  `origin/main`, after each repository moved its doctests line into `doctests` and its
  top-level test files into the directories of D3.
- `adapters/claude/statusline-command.sh`: the Claude Code status line, installed as
  `~/.claude/statusline-command.sh`, where the `statusLine` setting runs it. It shows the model,
  the effort, the tokens in and out, and the five-hour and weekly rate limits in green, yellow
  and red by use, with the time until the five-hour reset. It needs POSIX `sh`, `jq` and
  `date +%s` only, so it runs on macOS and Linux; the installed copy that it replaces called
  BSD `date -r`. The settings template does not hold `statusLine`, because
  `harness settings install` owns `permissions`, `hooks` and `sandbox` only.
- `harness install` renders the 18 Claude Code agents to oh-my-pi's agent directory,
  `$PI_CODING_AGENT_DIR` or `~/.omp/agent`, at `agents/<name>.md` for each. Each rendered
  agent has frontmatter with `name`, `description`, `tools` (mapped by `TOOLS` of
  `adapters/omp/adapter.py`: Read, Edit, Write, Grep, Glob, Bash, Agent→task,
  WebSearch→web_search, WebFetch→read;
  mcp__kaimon__<tool> → mcp__kaimon_<tool>), `model` as the role `@<tier>`, `effort` as
  `thinking-level` and `skills` as `autoloadSkills`, each value written as JSON; a
  generated-by comment; an "Under oh-my-pi"
  section from `adapters/omp/UNDER-OMP.md` for agents using Claude Code mechanisms (preloaded
  skills, worktree isolation, the Agent tool, the Bash tool's timeout, Kaimon tools); and the
  body. A tool with no oh-my-pi name or a wildcard, a tier outside `[omp]`, a `name:` that is
  not the file name, or a reserved name `main` or `sub` exits 2. No
  council copies. An installed oh-my-pi agent with no source is `EXTRA` in the dry run.

  `models.toml` gets an `[omp]` table: `opus`, `sonnet`, and `haiku` as strings. `config.yml`
  gets `modelRoles` with one role per tier and `default` set to the sonnet model. A missing
  tier, unknown key, non-string or blank value, or no `[omp]` table exits 2. `mcp.json` holds Kaimon
  alone: type http, url `http://127.0.0.1:2828/`, Authorization header with Bearer token
  from `~/.config/kaimon/opencode-token` (no secret in the file). `config.yml` sets no
  `enabledProviders`, so `~/.claude.json` and OpenCode's MCP servers are not imported.

  `render_agents` of `adapters/opencode/adapter.py` refuses a council keyed by a name that no
  source agent has, which it dropped with no error, and `load_models` refuses a seat whose
  `name` is not a string; the council of `examples/models.toml` is keyed by `julia-critic-high`.
  `hooks/probe.py` passes the example `[omp]` table to `render_config`. `harness test` gains
  cases for each of these, and a `dry_run` case with a regular token file that finds no
  "opencode-token" line in the output. The user's private `models.toml` needs an `[omp]`
  table before the next install, or the install exits 2.
- oh-my-pi reads the same instructions and rules. `harness install` writes
  `adapters/omp/OMP-DELTA.md` byte for byte as `AGENTS.md` in oh-my-pi's agent directory,
  `$PI_CODING_AGENT_DIR` or `~/.omp/agent`. Its first three lines import `~/.claude/RTK.md`,
  `~/.claude/instructions/core.md` and `~/.claude/instructions/research-tree.md`; the rest
  states the facts of oh-my-pi: no sandbox, the approval mode `write` and the guard extension;
  no session scratchpad, no worktree hook, nothing in the background; a directory-scoped
  `CLAUDE.md` loads only at the start, from the working directory up towards the home
  directory, so the model reads one below the working directory itself; the rules are
  listed by name and read through `rule://<name>`; the skills are the links of
  `~/.agents/skills/`. It is 3,508 bytes. Each rule that the Claude Code layer installs goes
  to `rules/<name>.md` in the agent directory, as that layer renders it, with its frontmatter
  written anew (`render_rule`): `globs` and `description` as JSON values, which YAML reads as
  the source's `paths` and `description` whatever the source's spacing, and the body byte for
  byte. oh-my-pi lists a rule by name, globs and `description` and never uses one whose
  `description` YAML does not read as a non-blank string, so a rule source exits 2 before
  anything is written unless its frontmatter, from line 1 `---` to the next line `---`, holds
  only one line `description: <text>` and at most one line `paths: ["…", …]`, no HTML
  comment, no tab, no whitespace at the start or end of a line and no control character. The
  text is plain or in double quotes and not blank, a U+FEFF counted as blank. Each refusal
  names the file and the line. A rule source in a subdirectory of `rules/` exits 2 too, as
  oh-my-pi reads no subdirectory of its `rules/`. An installed rule in oh-my-pi's `rules/` (a
  `.md` or `.mdc` file) with no source is EXTRA in the dry run, with its removal. No rule sets
  `alwaysApply`; no `RULES.md` is written; nothing is written below `skills/`.
  `rules/julia-tests.md` gets a `description`.
  `harness test` gains cases: the dry run lists `AGENTS.md` and one rule per source; the
  delta's first three lines are the imports; the delta is no larger than 5,114 bytes;
  `--apply` writes AGENTS.md byte for byte and each of 8 rules with `globs` equal to the
  source's `paths`, its description, no `paths` key and the body byte for byte, and nothing
  else (nothing below `skills/`); a rule source with no description, no frontmatter, an empty
  description or one below the frontmatter exits 2, names the file and writes nothing, and so
  does a rule source one or two levels deep in a subdirectory of `rules/`; the renderer refuses
  each of 49 other forms of the frontmatter, each refusal naming the file and the line, and
  takes 27, each read back with `json.loads` as the source's globs and description; a template
  rule reaches oh-my-pi rendered; a stale rule is EXTRA. The rule fixtures of the install cases
  and of the `install-drift.py` cases in `hooks/probe.py` carry a description.
- oh-my-pi gets a permission layer. `harness install` writes `config.yml` into oh-my-pi's agent
  directory, `$PI_CODING_AGENT_DIR` or `~/.omp/agent`, from the settings template that
  `harness permissions` reads: `tools.approvalMode: write`, `tools.approval.eval: deny`, `edit`
  and `write` allowed, and every Bash entry of the template as a `bash.patterns` rule, every
  `deny`, then every `ask` as `prompt`, then every `allow`, each in the template's order, because
  oh-my-pi takes the first rule that matches. A `:*` suffix renders to `*` after the same prefix,
  and a bare `Bash` to `*`; the template holds neither. The file is JSON below a comment header,
  which oh-my-pi 18.6.1 reads back (`omp config get`). Beside it go `extensions/guards.ts`, from
  the new `adapters/omp/guards.ts`, and the path list `extensions/guard-paths.json`: under `deny`
  the `read` denies of `adapters/opencode/plugins/guard-paths.json`, under `edit` the template's
  `Edit` and `Write` denies, both rendered. The extension runs `no-blind-stage.py`,
  `no-shell-file-write.py` and `gh-api-writes.py` from `~/.claude/hooks/` with `python3` on
  every `bash` call. It applies `deny` to the path of `read` and `grep` and to each word of a
  `bash` command, quotes removed and resolved against the call's `cwd` or the working directory,
  and `edit` to each path of an `edit` or `write` call; it adds `~/.omp/**`, oh-my-pi's own
  directory and its credentials, to both, and ignores case. Unlike OpenCode's plugin it fails
  closed: a guard that is missing, cannot run, exits with another status than 0 or 2, is killed,
  prints output that is not JSON or takes more than 10 s blocks the call, and so does a missing
  or malformed path list. With the dummy profile the patterns are 184 `deny`, 98 `prompt` and
  210 `allow`; the `deny` and `prompt` counts equal the `bash` counts of OpenCode's block less
  its two OpenCode-only rules. `hooks/probe.py` loads the extension under `node` with a stub of
  oh-my-pi's API and gains 81 cases, among them a `git push --force`, a `sed -i`, a `gh api`
  write, reads of `auth.json` by relative and quoted paths, edits of the installed hooks and of
  `~/.omp`, and each fail-closed path; `harness test` checks the dry run, the installed files,
  the path list and the patterns entry by entry. The cases set `PI_CODING_AGENT_DIR` to a scratch
  directory and the contract sweep unsets it, so that no run of theirs reaches the real `~/.omp`.
- `harness install --apply` writes, after the Claude Code layer, the stamp
  `~/.claude/.harness-install.json`: the sources (the neutral directories, `adapters/claude/`,
  `hooks/` and the tree instructions) and a SHA-256 over the installed path, mode and bytes of each
  file that the apply installs. A stamp that differs is a change, which the dry run lists and
  counts. The new `SessionStart` hook `hooks/install-drift.py` computes the same digest from the
  sources that the stamp names, and warns, as a `systemMessage` and as `additionalContext`, when the
  digests differ, when the stamp is missing or cannot be read, and when a source cannot be read or
  holds a symlink or a FIFO, naming the path. It runs no install, blocks nothing and exits 0; over
  56 files its digest takes about 3 ms. `install.py` takes the stamp's digest from the hook's
  `digest_of`, over the plan it installs, so the stamp and the check are one computation, and a
  source edited while the apply runs is drift. The settings template denies `Edit` on every
  installed path below `~/.claude`: `CLAUDE.md`, `RTK.md`, the stamp, `agents/**`, `commands/**`,
  `instructions/**`, `rules/**` and each of the 11 skills by name, so `skills/synced/` stays
  writable. The `ask` rules of `CLAUDE.md`, `RTK.md`, `agents/**` and `rules/**` go, and
  `hooks.SessionStart` runs the hook. The `edit` block of `adapters/opencode/opencode.jsonc` follows
  the template, but an OpenCode-only `ask` after it still decides `rules/**` (K10). `hooks/probe.py`
  gains 16 cases for the hook against an installation in a fixture (353 in all), and `harness test`
  checks the stamp, a source edited during the apply, and that each installed path is a deny and the
  writable paths are not (682 cases).
- OpenCode reads its own global instruction file in place of `~/.claude/CLAUDE.md`, the Claude
  Code mechanics. `harness install` writes `adapters/opencode/OPENCODE-DELTA.md` as `AGENTS.md` in
  OpenCode's configuration directory; the dry run lists it as `AGENTS.md from OPENCODE-DELTA.md`,
  and a hand-made `AGENTS.md` that differs is `REPLACE`, with no merge. The `instructions` of
  `opencode.jsonc` list exactly `~/.claude/RTK.md`, `~/.claude/instructions/core.md` and
  `~/.claude/instructions/research-tree.md`, and the comment gives the delta's budget, 5 KB. The
  delta states OpenCode facts instead of corrections of `~/.claude/CLAUDE.md`, at 4,979 bytes
  against 5,114: "never create an `AGENTS.md`" becomes "this is the one `AGENTS.md`", and the
  rule against an `AGENTS.md` in a directory of the tree stays. The delta orders the council
  seats alphabetically, so `julia-critic-deepseek-v4.1-flash` is `1b` and
  `julia-critic-gpt-6-sol` is `1c`. `harness install` warns, with the value, when
  `OPENCODE_DISABLE_CLAUDE_CODE_PROMPT` or `OPENCODE_DISABLE_CLAUDE_CODE` holds a value that
  OpenCode reads as true (`true`, `yes`, `on`, `1` or `y`): either takes `CLAUDE.md` out of
  OpenCode's project file names, so every directory-scoped `CLAUDE.md` stops. The global file
  goes to `$OPENCODE_CONFIG_DIR` when that is set, as OpenCode reads it from there.
  The harness-neutral paragraphs and sentences of `adapters/claude/CLAUDE.md` move byte for byte:
  `--no-verify` for maintenance commits, a repository query from its root, the zsh colon trap
  and the meaning of a failed status command and of a pipe's status into
  `instructions/core.md`, and the two working directories, the precedence of the more
  specific file, the worktree location and removal, Claude Code's `.claude/worktrees/`, a silent
  push to `main` and the installed-copy rule into the tree instructions'
  `instructions/research-tree.md`. Five places change a word or two to read in their new file or
  without their moved neighbour. Claude Code reads the same words as before, outside the
  headings and those changes. The preamble of each rendered OpenCode agent names the global
  `AGENTS.md` in place of `OPENCODE-DELTA.md`, so the next install replaces all 20: the 18 agents
  and the two council copies. The drift check for an `opencode.jsonc` that names a missing
  delta is gone with the name.
- The Claude Code instruction layer moved from `~/.claude` into the neutral directories and
  `adapters/claude/`: the 18 agents, the 11 own skills (14 files), the rules except
  `meta-repository.md`, `CLAUDE.md`, `RTK.md`, `instructions/core.md` and the two commands, byte for
  byte except the lines that named a repository of the user's tree, an organisation or a personal
  string. Those lines now name `Packages/Example`, a package by its role, or the tree instructions,
  which hold the names. `instructions/profile.md` and `rules/meta-repository.md` moved to the tree
  instructions; the first is renamed `instructions/research-tree.md`, which `CLAUDE.md` imports and
  the `instructions` list of `adapters/opencode/opencode.jsonc` names. After an `--apply`, the
  installed `instructions/profile.md` is reported as `EXTRA`. The text that told a session to edit
  an installed copy names its source and the user's `harness install --apply`. `harness install`
  renders the OpenCode agents from `agents/`, not from `~/.claude/agents/`, and the frontmatter
  cases parse the agents and skills of the neutral directories, not the machine's.
- New `.githooks/pre-push`, `.github/workflows/test.yml` and `.github/workflows/julia.yml` gate
  pushes and testing. The pre-push hook runs on every push to `main`, testing the pushed commit
  (never the working tree) with `bin/harness test` on `python3` and `python3.11`, the compile
  check, `shellcheck` over the shell files, and the Julia test files that the changed paths
  select; a push to any other branch runs nothing. `test.yml` runs the Python checks, `shellcheck`
  and `actionlint` on every push, pull request and dispatch. The workflows pin every `uses:` to a commit SHA with the version in a
  comment, declare `permissions: contents: read`, and use one concurrency group per ref with
  cancel-in-progress; Julia testing runs on Julia 1.13 when a `.jl` file or `Project.toml`
  changes, with fatou 0.22.0 on the `PATH`, which `mutate.jl` needs. README.md gains a `## Tests` section describing the tests. A push of a README-only
  commit to `main` takes about 28 s with the Python steps on both interpreters. `hooks/probe.py`
  closes K5: the cases now run in a git work tree of the fixture, whose `.gitignore` ignores
  `__pycache__/`, never the checkout. Before, with the checkout under `/tmp/` or `$TMPDIR`,
  27 cases failed, because `no-shell-file-write.py` treats such paths as scratch; this unblocks
  every run in a temporary directory. `bin/harness test` in a clone under `$TMPDIR` now gives
  `600 cases, 0 wrong` on both `python3` and `python3.11`.
- `harness test` runs, after each module's own cases, the hook probe `hooks/probe.py` and then
  a contract sweep, `lib/harness/sweep.py`, with one summary line for all three: 518 cases here
  (143 + 337 + 38), in about 10 s. It exits 1 when any case is wrong, a probe case included.
  The probe runs on a fixture `HOME` one level below a temporary directory, with
  `Packages/Example` and `~/.claude` as repositories, so it passes with an empty `HOME`, where 9
  cases failed before, and with `TMPDIR` unset; it names no `/Users/` path. The probe and the
  sweep drop the caller's `GIT_*` variables, so a `GIT_DIR` cannot send their git commands to
  another repository. The hooks get that `HOME` spelt with two leading slashes,
  because `no-shell-file-write.py` treats every path whose text begins with `/tmp/` or
  `$TMPDIR` as scratch. Each Python hook runs with the probe's own interpreter, not its
  shebang, with a 30 s timeout. The sweep runs the dry run of every verb except `format` and
  `ci-protection` on a fixture `HOME` and `RESEARCH_ROOT`: it exits 0 or 1 and changes no
  file; each missing precondition exits 2 with one line; and for `githooks`,
  `wiki-lint-hook`, `workflows`, `trust` and `settings install` the dry run after `--apply`
  exits 0. Fixed on the way: `settings surface`, `twins`, `domains` and `install` with no
  `~/.claude/settings.json` exit 2 with `no settings file at <path>`, not a traceback, and with
  one they cannot read exit 2 with `cannot read <path>: <reason>`.
- `harness install` now copies the Claude Code layer into `~/.claude/` from the neutral
  directories, `adapters/claude/` and `hooks/` in this repository, and the tree instructions,
  the private directory the profile key `tree_agents` names. The neutral directories,
  `adapters/claude/` and the tree instructions mirror the layout of
  `~/.claude/`; the tree instructions' `README.md` is not installed. A file is copied byte for
  byte unless `CLAUDE_TEMPLATES` lists its installed path (empty for now); a template is rendered
  with the profile. A hook keeps its source's mode, and every other file is installed 0644.
  Agents and hooks install from `agents/` and `hooks/` only: a file below `agents/` or `hooks/`
  in the tree instructions is not installed, and is reported as a `SKIP` line, not counted. It
  exits 2, before anything is written, on a missing `tree_agents` key, a value that is not the
  absolute path of a directory, a source that holds `settings.json` or `settings.local.json`, a
  symlink, an entry that is neither a file nor a directory, or a directory or file that cannot be
  read in a source, a path that two sources hold (both named, and compared with case and Unicode
  form folded, on every platform, as the default macOS volume compares them), an installed path or
  a directory above one that is a symlink, or an installed path that is not a readable file below
  directories. An installed file with no source, below a top-level directory the layer writes
  into, is reported as `EXTRA` with its `rm` command, not counted and not removed; `skills/synced/`
  and hidden names are not searched, and a directory there that cannot be read exits 2, before
  anything is written. A mode-only difference is reported as `MODE` and counts as a change. `settings.json`
  is not written; when `harness settings install` would change it, or it cannot be compared, a
  warning says so. `~/.claude.json` is neither read nor written. `harness test` gains 50 cases
  for this layer, run on a scratch HOME. The contract sweep's fixture holds the tree
  instructions, and the sweep gains one case: `install` without them exits 2 with one line.
- The frontmatter parser closes its remaining gaps, and `KNOWN_ISSUES.md` goes with its last
  entries, K1, K2 and K3. It also rejects DEL (U+007F), the C1 controls U+0080–U+009F (NEL
  included), LS (U+2028) and PS (U+2029) with the line and the code point, and a tab at the
  start or the end of a plain value or a list item; spaces at the edges of an item are dropped,
  as for a value. K1: `tools` and `skills` take a block list and every other key a value, so
  `tools: Read, Bash` exits 2 instead of rendering `bash: deny`, and `skills: julia-structure`
  instead of one `allow` line per character. K2: a profile that
  is not TOML or not UTF-8, and a `models.toml` that is not UTF-8, exit 2 and name the file,
  with no traceback. K3: where `stat` of the Kaimon token raises, as under the Claude Code
  sandbox, `harness install` prints a warning that names the path and the error and
  goes on. `harness test` covers each of these.
- OpenCode: the council preamble counts the seats of `[opencode.councils]` in `models.toml`
  ("Round 1 has two critics here, `1a` and `1b`" for one seat), and no seat is named in fixed
  text: `OPENCODE-DELTA.md` tells the dispatcher to spawn each council copy as `1b`, `1c`, … in
  the alphabetical order of their names. A council with no seat or with more than eight, and a
  seat name used twice or by another agent, exit 2 and name the file. The rendered agents of
  the current tables do not change.
- **OpenCode generators are now Python**: `adapters/opencode/adapter.py` replaces the three Julia
  generators (`generate-agents.jl`, `generate-permissions.jl`, `generate-skill-links.jl`);
  `opencode/scripts/` is gone. The 20 auto-generated OpenCode agents no longer live in
  `opencode/agents/`; `harness install` renders them from `~/.claude/agents/` on every run,
  so the next install reports those 20 files as `REPLACE` once. The output equals the Julia
  generators' byte for byte except the generated-by comment, which names `harness install`.
  The model tables — the model of each tier, the per-agent overrides, the variants, the
  reasoning effort and the critic councils — leave the code for `models.toml` beside the
  profile, `harness --models F` or `$RESEARCH_HARNESS_MODELS`; `examples/models.toml` shows the
  layout. A missing table, one without `[opencode]`, or an agent whose tier has no entry exits
  2 and names the file. `harness leaks` with the real profile reports 0 hits: its 10 were all in
  the committed agents.
- `harness permissions [--apply]` replaces `generate-permissions.jl --write`: its dry run
  prints the round-trip report and what would change in `adapters/opencode/opencode.jsonc` and
  `adapters/opencode/plugins/guard-paths.json`. A skill link of the generator's own whose skill is
  no longer curated is now `REMOVE`, counted as a change in the dry run, because `--apply` removes
  it; the Julia `--check` reported it as `EXTRA`, uncounted. A foreign entry in
  `~/.agents/skills/` is reported with its `rm -r` command and not counted.
- The frontmatter parser is strict: a new parser in `lib/harness/frontmatter.py` enforces
  ten keys with plain or double-quoted values and block lists of plain strings only; flow
  lists, block scalars, comments, anchors, duplicate or unknown keys, and a CR or any other
  C0 control character (U+0000–U+001F) except tab exit with status 2 and name the file and
  line.
- **The ten replaced scripts are gone**: `install-githooks.sh`, `install-wiki-lint.sh`,
  `install-workflows.sh`, `push-all.sh`, `ci-protection.sh`, `format-tree.sh`,
  `opencode/install.sh`, `trust-research-repos.py`, and the shims `audit-permissions.py` and
  `render_profile.py`. Every comment, hook message, agent and the README name the `harness`
  verb; `README.md` documents the command, its contract and `PATH`. The comment headers of all
  five workflow templates and of the three hooks change, so the next roll-out writes every copy.
  The OpenCode critics are regenerated from their sources.
- `bin/harness` is the front door to the tooling, a Python 3.11 command with one contract: a
  verb that changes something is dry by default and exits 1 when it would change something,
  `--apply` changes it, exit 2 is a usage error or a failure. `harness --profile F` names the
  profile for every verb. The first verbs are `render`, `get`, `leaks` and `test`, from
  `scripts/render_profile.py`, whose code is now `lib/harness/profile.py`; the old script is a
  shim with its old command line until its callers move.
- `harness githooks`, `harness wiki-lint-hook`, `harness workflows` and `harness trust` do what
  `install-githooks.sh`, `install-wiki-lint.sh`, `install-workflows.sh` and
  `trust-research-repos.py` do, which stay until their callers move. `harness githooks` reports
  only what differs — a file's bytes, a hook's execute bit, `core.hooksPath` — where the script
  listed every repository; both installers name each repository whose `core.hooksPath` a
  sandboxed session could not set.
- `harness push-all`, `harness ci-protection [--remove-classic]` and `harness format` do what
  `push-all.sh`, `ci-protection.sh` and `format-tree.sh` do, which stay until their callers
  move. `harness ci-protection` reads each ruleset and the repository's two flags first and
  writes only what differs, where the script wrote every repository on each run; the ruleset
  check of `--remove-classic` is Python instead of `jq`, with its own cases. `harness test` runs
  the cases of every module.
- `harness settings <sub>` is `audit-permissions.py`, now `adapters/claude/adapter.py`. Its `diff`
  and `install` are one verb: `harness settings install` is the dry run that `diff` was, and
  `--apply` merges. `harness install` does what `opencode/install.sh` does, and exits 2 where
  the script went on silently after refusing to replace an `opencode.jsonc` that holds a
  literal credential. `settings/audit-permissions.py` is a shim with the old command line, and
  `opencode/install.sh` stays, until their callers move.
- **The Julia scripts have their own environment.** `Project.toml` declares the six packages
  they load beyond the standard library — `ExplicitImports`, `JSON`, `JuliaFormatter`,
  `JuliaSyntax`, `TestEnv`, `YAML` — with `[compat]` bounds and no manifest. `harness install
  --apply` copies it to `~/.local/share/research-harness/julia/` (`$RESEARCH_HARNESS_JULIA`) and
  instantiates it there, adding the General registry to a new depot; `julia-update.jl` updates
  that copy, never the checkout's. Each script that loads one of the packages puts the
  environment first in `LOAD_PATH`, so no caller passes `--project=@v1.13`;
  `explicit-imports.jl`, `mutate-worker.jl` and the test driver of `run-tests.jl`, which run
  inside a package's environment, put it last. The formatting stage of `pre-commit` and
  `pre-commit-wiki` follow. With an empty depot, `harness install --apply` and then every
  script's own test pass. **The installed `julia-update.jl` in `~/.local/bin/` needs a
  reinstall.**
- The sources name no repository of the research tree and no organisation. Three new profile
  keys: `repository_roots`, the directories that hold the tree's repositories; and
  `docs_exceptions` and `docs_additions`, the repositories that keep their own documentation
  workflow, which `githooks/install-workflows.sh` and `verify-workflows.jl` read instead of their
  own lists. **An installed profile without the two `docs_` keys stops both scripts.**
  `render_profile.py leaks` also searches the repository for every directory name below
  `repository_roots` and every `org` entry, as whole words, and allows the repository's own
  `owner/name`; `render_profile.py get KEY` prints a profile value for a shell script.
  Comments keep the mechanism without the incident; examples name `Packages/Example`;
  `release-notes-test.jl` builds its changelogs instead of reading the packages' own, and the
  two `probe.py` cases that need a real work tree use the harness checkout. The comments of the
  workflow templates `CI.yml`, `Documenter.yml` and `codecov.yml` change too, so
  `verify-workflows.jl` reports every installed copy as drifted until the next roll-out with
  `install-workflows.sh --apply`.
- `verify-workflows.jl` reads its templates next to itself; it still read them below
  `Environment/Harness/`, which no longer exists, and failed on the first template.
- The checkout is `~/Research/Harness/`, no longer inside `Environment/`. A new profile key,
  `harness`, holds its absolute path: `adapters/opencode/opencode.jsonc` and
  `generate-permissions.jl` write `{harness}` for it, and the instruction path of
  `OPENCODE-DELTA.md` no longer relies on OpenCode's `~` expansion. **An installed profile without
  `harness` stops the render** of `opencode.jsonc`, and so `install.sh`, with the unknown-key error.
  The git hooks, the wiki hook, `install-workflows.sh`, `ci-protection.sh`, `repo-drift.js` and the
  ast-grep configuration name `Harness/` below the research root. The installed copies that still
  name `Environment/Harness/` work through a link there until they are reinstalled.
- OpenCode: seat `1b` of the round-1 critic council is `julia-critic-gpt-6-sol`, GPT-6 Sol on
  Azure at `reasoningEffort: high`, in place of `julia-critic-sonnet-5.5`, so the council needs
  no second Anthropic model. In the critic probe it found 3 and 5 of the head's five defects in
  7–9 minutes, against Sonnet's 4 and 2 in 9–10. `generate-agents.jl` gains `REASONING_EFFORT`,
  which writes `reasoningEffort:` for a model with no OpenCode variant: OpenCode sets no effort
  for a `gpt-6-*` ID. The seat needs `AZURE_RESOURCE_NAME` where OpenCode starts. An installed
  `julia-critic-sonnet-5.5.md` is left in place by `install.sh` and must be removed by hand.
- A private profile holds every value that names a person, an institution or a machine:
  `~/.config/research-harness/profile.toml`, with the dummy `examples/profile.toml` as its
  schema. `scripts/render_profile.py` renders a template with it, and its `leaks` command
  searches the repository for the profile's `leak` strings.
- `settings/settings.proposal.json` is a template: `{home}`, `{org}`, `{extra_domain}`,
  `{protected_dir}` and `{memory_project}` replace the home path, the five organisations, the
  institution's resolver, the synchronised share and the memory directory. Every
  `audit-permissions.py` command renders a file that holds a placeholder, so `diff` and
  `install` compare and merge the render. On the template machine the render equals the live
  file.
- `hooks/cc-status` passes a hook event to iTerm2's `cc-status` utility and exits 0 where
  iTerm2 is not installed. The ten status hooks of the settings template call it, so the
  template serves a machine without iTerm2 (settings round fifty-eight).
- OpenCode: `generate-permissions.jl` writes `{home}` for the home directory, so
  `opencode.jsonc` and `plugins/guard-paths.json` hold no machine's path. The model providers
  come from the profile's `opencode_providers`. `install.sh` renders both files with the
  profile before it compares and copies them.
- `generate-permissions.jl` reads the settings template instead of the live
  `~/.claude/settings.json`, so the generated block keeps `{home}` and `{protected_dir}` and
  needs no machine to run. A text render repeats a line that holds a list placeholder once
  per item.
- `launchagents/`: the plists are templates named by job — `kaimon.plist`,
  `julia-update.plist`, `claude-autocommit.plist` — with `{home}` and `{launchd_prefix}`.
  `render_profile.py render` writes the installed copy. `julia-update.jl` reads the Kaimon
  job's label from the profile, so it needs the profile at run time.
- `hooks/probe.py` and `agent-workflows/repo-drift.js` name no home directory: the probe
  cases use the running user's home, and the workflow takes the research tree's root from its
  first repository path.
