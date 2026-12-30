# A part that predicts what another tool reads or does — evidence

Full mechanisms, remedies, and attributions for `predicts-tool.md`. Search by ID (`[PT-NN]`).

- **[PT-01]** **the design: fail closed or canonical re-emission, never emulation.** Refuse every input the
  code cannot read for certain, or write the value in a form whose reading is certain, such as a
  JSON string in YAML. A spec that makes the code mirror another tool's parsing is a `decision`
  part (O1 and O2, *Unify the agent configuration*; part B, *Unify the test suites*)
- **[PT-02]** the closed set of inputs the code accepts, written as a grammar or a list; everything else is
  refused with its line
- **[PT-03]** the reader the tests compare against: the other tool itself, run on the case, where it can run
- **[PT-04]** a closed grammar that fails closed but is narrower than the tool that reads the value: real
  values of that tool are refused, such as a Bedrock model ID with `:` or a Vertex one with `@`;
  list the other tool's real value forms in the grammar's cases (N3 verify 2, *Unify the agent
  configuration*)
- **[PT-05]** a probe that names the version of the tool's CLI, while the run it measures used another build:
  read the version from the run's own record, such as a transcript's `"version"` (X, *Unify the
  agent configuration*)
- **[PT-06]** a configuration key moved onto an entity that holds more roles: whatever a renderer attaches to
  the key's entity now reaches every role, such as a round-1 council preamble in the verify critic.
  Grep the renderers for the key's consumers (X, *Unify the agent configuration*)
- **[PT-07]** test fixtures of another tool's output written from memory of its format: record them from the
  tool and strip the private fields; keep synthetic ones only for shapes the tool cannot give on
  demand. A recording that starts a nested `claude -p` is the user's to run, because the auto-mode
  classifier refuses it (Q round 1, *Unify the agent configuration*)
- **[PT-08]** a filter on the tool name tested only with an event that lacks the input the filter guards: a
  `read` event with no `command` passes with or without the `shell` filter; give the other tool's
  event the guarded input (W1 round 1, *Unify the agent configuration*)
- **[PT-09]** a case meant for one guard that an earlier check stops first: `sed -i` never reaches
  `no-shell-file-write.py`; give each guard a case that only it refuses (W1 round 1, *Unify the
  agent configuration*)
- **[PT-10]** **a case meant for one guard that a *later* guard now also catches, when both raise the same error
  type:** a fix adds an `isempty` guard after a two-times guard, and a one-time input trips the new
  guard with the same `ArgumentError`, so an `isa ArgumentError` test passes whether or not the
  two-times guard is dropped, and a named mutant that the test caught survives (P25 verify 2,
  *Rewrite the reduced basis packages*). **Assert the refusing guard's own phrase, not the type
  alone.** The mirror of the entry above: there an earlier check hides the case, here a later one
  hides the mutant. The ast-grep rule `test-throws-bare-type` finds a bare type under `test/`
- **[PT-11]** **a guard's phrase that a library error also writes:** Base's matrix-product `DimensionMismatch`
  says "a matrix of size …" too, so a test that asserts that phrase as a substring passes when the
  guard is removed and a later `mul!` raises, and the mutant that drops the guard survives. A phrase
  that a spec or a ruling prescribes binds the same way. Assert the guard's whole message with an
  anchored pattern (`r"^…$"`), add a case that the pattern matches no message of the library
  (matrix product, broadcast) and not the other guard's message, and print the library's messages
  before a phrase enters a spec. The refinement of the entry above: the phrase must be one that only
  the guard writes (A verify 2, *Implement multi-modal symplectic autoencoders*)
- **[PT-12]** **a short expected value asserted as a substring of a line that also holds temporary paths:**
  `"x" in out` passes when a tempfile name holds an `x`, about one run in five and every run under
  such a `TMPDIR`, so the mutant that drops the name from the line survives by chance. Assert the
  whole line, or use a value that no generated path can hold (G3b round 1a, *Sandbox the agent
  frontends*)
- **[PT-13]** **a refusal message that names several values, tested on a case where two of them are equal:** a
  message can name the outer scale and the march's scale, and a test at `χ = 2` matches either, so a
  mutant that drops one of the two sentences survives; the equal case never separates them. Give
  each named value a different number, and assert each at its own place in the phrase. This binds a
  critic's or an advisor's prescribed case too (P38b verify 2, *Rewrite the reduced basis packages*)
- **[PT-14]** a live probe whose prompt the model refuses on its own, such as a read of a credential file in a
  subagent: no tool call runs, and the probe measures nothing; probe with a command the model has
  no reason to refuse (W1 clause 6, *Unify the agent configuration*)
- **[PT-15]** a settings change predicted to leave Claude Code's dialogs as they are: a `git -C` command runs
  sandboxed and is approved unless an `ask` or `deny` names it, so narrowing a `git -C` ask removes
  dialogs whatever `allow` holds (L, round sixty-four P2, *Unify the agent configuration*)
- **[PT-16]** a check that reads a field the tool fills from several backends, or that the host's own
  configuration reshapes: `git`'s `%G?` is `G` for a trusted OpenPGP or X.509 signature as well as
  an SSH one, and `log.showSignature = true` puts text before the format. Pin the backend and the
  options on the call (`-c gpg.openpgp.program=false`, `--no-show-signature`), and test each
  backend the host can hold (E1 round 1, *Synchronise the machines with chezmoi*)
- **[PT-17]** a `git` call whose output a check parses, with its options pinned but not its environment:
  `GIT_DIFF_OPTS=--unified=3` overrides `-U0`, and a global `--literal-pathspecs` makes `git` exit
  128 when `GIT_ICASE_PATHSPECS` or `GIT_GLOB_PATHSPECS` is set. Remove from the call's
  environment the variables that override or conflict with its options, keep `GIT_DIR` and
  `GIT_INDEX_FILE`, and test each variable of git(1)'s *Git Diffs* section and each
  `GIT_*_PATHSPECS` variable (J4b finish, *Strengthen the Julia coding layer of the harness*)
- **[PT-18]** a file path passed to `git` as a pathspec: `git` reads it as a glob, so `src/[a].jl` also matches
  `src/a.jl`. Pass `--literal-pathspecs`, or `:(literal)` on each path (J4b round 1, same task)
- **[PT-19]** a test that runs a fast program with an `IOBuffer` on its stdin: the program can exit before
  Julia's writer task runs, and `run` throws `EPIPE` at random, more often under load. Give the
  child `devnull`, for example through `read(cmd, String)` (J4b round 1, same task)
- **[PT-20]** a catch-all `catch` around a load whose failure the step reads as a skip: it also turns an
  `InterruptException` into the skip. Rethrow it (J4b round 1, same task)
- **[PT-21]** a matcher fix that tries every start and rebuilds the text for each start: the cost grows with
  the square of the word count, and a long line passes a hook's timeout, so a legitimate command
  fails or a padded line gets through. Build the text once and place each literal part with one
  search; add a case that runs the hook as a process with its own timeout on a line of many
  thousand words (G1 verify 3, *Add the Antigravity frontend*)
- **[PT-22]** a shell line continuation, a backslash-newline, that the word split keeps inside a word: `sh`
  joins `push \<NL>--force` into `push --force`, and a check on the raw word misses it. A join of
  the pair must keep the shell's comment rule: a `#` at a word start ends at the newline, so
  `echo a #\<NL>cat ~/.ssh/id_ed25519` still runs line 2, and a join that ignores this hides the
  line from the check; a `#` inside a word is no comment. Check the raw line and the joined line,
  and refuse when either reading refuses: the union fails closed, where one emulated reading misses
  the forms it does not copy (G1 verify 3 to verify 5, *Add the Antigravity frontend*)
- **[PT-23]** a fail-open reader reused as a security decision: a parser written to give advice, which lets a
  line through when it cannot read it, decides what leaves a sandbox, so every line it reads
  differently from the shell is an escape. A `#` comment and an ANSI-C quote `$'…'` each hid a
  second command from shlex, and each fix screened one form. Gate the reader with a closed grammar
  that every target shell reads the same way, and keep any other line inside (G7 round 1 to
  verify 2, *Add the Antigravity frontend*)
- **[PT-24]** a program put first on the `PATH` by a shell start file: it is first only in a shell that reads
  that file. A `zsh -c` reads `.zshenv` and not `.zshrc`, so a shim that `.zshrc` puts in front
  is not the `julia` of a frontend whose Bash does not read `.zshrc`. Check `command -v <name>`
  in each frontend's own shell (M1, *Sandbox the agent frontends*)
- **[PT-25]** a named mutant whose symptom the spec reasons from another shell: zsh does not split an unquoted
  `$*` unless `SH_WORD_SPLIT` is set, so `$*` for `"$@"` keeps `a b` whole and drops only an empty
  argument, and the spec's `a b` case let the mutant live. Run each shell mutant in the shell that
  reads the code before its `catches:` line names a symptom, and give the case an empty argument
  (G0 build, *Sandbox the agent frontends*)
- **[PT-26]** a table of a program's options that knows only the `=` form of a valued option: `julia` reads
  `--startup-file no -e 1` as `--startup-file=no`, so a reader that takes `no` for the script
  misses the probe. Run the program on each option with its value in the next word, and give the
  table a case of that form for each member (J7b round 1, *Strengthen the Julia coding layer of
  the harness*)
- **[PT-27]** a reader of shell commands that takes the first word after a separator for the program: a
  reserved word such as `then`, `do`, `!` or `{` leaves the next word the command name, so
  `for f in a b; do julia -e …; done` hides its `julia`. Skip the reserved words before the program
  and read a group `( … )` or `{ …; }` with the input of the command that holds it (J7b round 1,
  *Strengthen the Julia coding layer of the harness*)
- **[PT-28]** a file that an installer copies into another repository, where that repository's own gate reads
  it: a hook program that is not in the style of the packages' formatter makes the installed
  pre-commit hook refuse the commit of its own files. Run the target's gate on the installed copy
  in a case (P3 round 1, *Make the Harness enforce strict Python*)
- **[PT-29]** a map that reuses a source text for a value, keyed by the value: two texts that the merger's
  parser reads as one value can read differently for the file's owner, such as `-0` and `0`, which
  Python reads as the integer 0 and a JavaScript reader as -0 and 0. Reuse a text only where it is
  certain to denote the exact value written, and write every other value canonically (B1 verify 2,
  *Make the Harness enforce strict Python*)
- **[PT-30]** a second reader brought in to decide such a certainty, whose domain is narrower than the first
  reader's: `Decimal` raises on a float exponent that `json` reads as 0.0, so the check itself
  crashed every merge of such a file. A reader that judges must fail closed: an input it cannot
  read is "not certain" (B1 verify 3, *Make the Harness enforce strict Python*)
- **[PT-31]** a decision that names a function of another tool from memory: `Base.iskeyword` does not exist
  in Julia 1.10 to 1.14, so the fix round that was to call it stopped, and the user had to choose
  again. Probe each named function with `isdefined` on the floor and the newest version before it
  enters a decision (P6 fix round, *Make the Harness enforce strict Python*)
- **[PT-32]** a decision that adds an entry with a number, such as a `KNOWN_ISSUES.md` ID: the spec's clauses
  and checks that name the old highest number stay, and the gate and the critic then fail the
  branch on the spec. Grep the spec for the old number when a decision adds one (P6 gate,
  *Make the Harness enforce strict Python*)
- **[PT-33]** **a callback documented as a function of vectors and called on a matrix:** the code has to guess
  what the caller's function returns for the whole batch, and every guess is another shape — a
  scalar spread over the columns, a `Vector` passed through, a `Matrix` of another precision. Call
  the callback on exactly what its documentation names, one column pair at a time, and build the
  batched result yourself; three critic rounds went into the guesses (D verify 2 and verify 3,
  *Extend the Lagrangian network package with the methods of the literature*)
- **[PT-34]** **a path check written per segment, with an exemption for one form:** `token is None or rest`,
  added in a fix round, let a final `/` through: a check that a fix adds can regress at its own
  edge. Write the accepted forms as one closed grammar — a start, then `/` and segments that are
  not empty, `.` or `..` — with a matrix of each refusal in each start form, and a mutant that
  restores the exemption (D1 verify 2, *Sandbox the agent frontends*)
- **[PT-35]** **a list of local listeners filtered on the literal loopback addresses:** a server bound to every
  interface, `*:<port>` in `lsof`, also answers on `127.0.0.1`, and the probe skips it. Map the
  wildcard to `127.0.0.1`, with one probe per address and port, and give the case a `*:<port>`
  line (E4 round 1, *Sandbox the agent frontends*)
- **[PT-36]** **a number argument checked with `str.isdigit`:** it accepts every Unicode digit, and `int` reads
  them, so `--timeout ٣` runs with 3. Check `isascii()` as well, and give the refusals a case with
  a non-ASCII digit (E4 round 1, *Sandbox the agent frontends*)
- **[PT-37]** **a deny added to a sandbox's file list and not to the frontends' own read-tool denies:** a
  frontend's read tool runs outside the shell sandbox, so it still reads the file. Add the path to
  each frontend's read deny too, such as `Read(…)` in the settings and OpenCode's
  `guard-paths.json`, with a case per frontend (E5g round 1b, *Sandbox the agent frontends*)
- **[PT-38]** **a path rule tested only in the spelling that the code compares:** `~/s/` and `~//s` name the
  path `~/s`, and a case with only `~/s` does not tell a string compare from a compare of the
  normalised path, so a mutant that keeps the spelling survives. Give the rule a case in each
  spelling (E5g verify 2, *Sandbox the agent frontends*)
- **[PT-39]** **a link check on the bind sources of one kind, or below one tree:** `bwrap` follows a symbolic
  link in every bind source, so a check of the read-only binds below `~/Research` misses a
  writable bind below `~/.julia` that another job can replace with a link. Check the source of
  every bind flag below every tree that a job writes, and give each flag a case (D2 verify 2,
  *Sandbox the agent frontends*)
- **[PT-40]** **a mount point that pins a path against a live writer, computed from the other job's sources
  only:** a pin is a bind source too, so the other job must pin it as well, and a later bind of a
  parent path covers an earlier pin. Compute the pins of both jobs to a fixed point, count a path
  as pinned only while no later bind in the same namespace covers it, and test the closure on a
  list with nested write paths in both jobs (D2 verify 3, *Sandbox the agent frontends*)
- **[PT-41]** **a rule "at or below a path" tested only strictly below it:** a mutant that drops the equality
  arm survives. Give the rule a case for the path itself, for each path it names (D2 verify 4,
  *Sandbox the agent frontends*)
- **[PT-42]** **a sandbox profile checked against one platform's rules only:** srt grants rights differently on
  each platform. On Linux a write path is bound writable and so readable; on macOS a write path
  below a denied read gets write but not read, unless a read path lists it. A split of the read
  paths checked against the Linux mount order alone left a write path unreadable on macOS, and
  the boxed `git` could not read the `.git` file it wrote. Model the profile under each
  platform's rules, with each frontend's settings, and give the read and the write of each path
  that the part touches a case (W4, the Mac live test, *Reach the worktree broker under agentbox
  on Linux*)
- **[PT-43]** **a no-op case whose input already holds what the change adds:** the only case for "the list
  stays as it is where nothing applies" already held the staging directory, so a mutant that
  appends it wherever it is missing passed every case. Give the no-op rule a case whose input
  lacks the added item, and the empty input (W5 round 1, *Reach the worktree broker under agentbox
  on Linux*)
- **[PT-44]** **a secret held in a shell variable that a caller may have exported:** `token=$(…)` in a bash
  script keeps the export flag of a caller's `token`, so an `exec` or any child after it receives
  the secret in its environment. `unset` the name before the assignment: an `unset` after the last
  use still gives the secret to every child in between. Test with a caller that exports the name
  (E5m, *Sandbox the agent frontends*)
- **[PT-45]** **a no-prompt flag that covers one prompt route of several:** `GIT_TERMINAL_PROMPT=0` stops git's
  terminal prompt, but `credential fill` still runs `GIT_ASKPASS`, `core.askPass` or `SSH_ASKPASS`,
  which can open a dialog whose answer becomes the secret, and a credential helper can open its
  own, such as Git Credential Manager without `GCM_INTERACTIVE=never`. A set but empty
  `GIT_ASKPASS` stops the three askpass routes (git `prompt.c`); test each route (E5m, *Sandbox
  the agent frontends*)
- **[PT-46]** **a wrapper that hands a tool a token and removes only the other token variables:** the
  variables that choose the host or the transport still steer the token. gh sends `GH_TOKEN` to
  the host of `GH_REPO` when that host is a subdomain of `ghe.com` or `github.localhost`, and glab
  reads `GLAB_API_PROTOCOL`, `GLAB_SKIP_TLS_VERIFY` and `GLAB_CA_CERT`. Read the tool's own list
  of environment variables (`gh help environment`, `glab config --help`), remove each one that
  names a host, a protocol or a trust anchor, and give each a case (E5n1 round 1a, *Sandbox the
  agent frontends*)
- **[PT-47]** **a decoded secret written into a line protocol:** a token that percent-decodes to a newline adds
  lines to git's credential reply, such as a second `host=`. Refuse a control character in each
  decoded field, and give the refusal a case with `%0A` (E5n1 round 1b, *Sandbox the agent
  frontends*)
- **[PT-48]** **a name pattern tested only with names that start outside its class:** `../x` and `-x` fail
  `match` and `fullmatch` alike, so a mutant that drops the anchor at the end survives, and `a.b`
  then reads `a.b.age`. Give the refusals a name that starts inside the class and leaves it later
  (E5n1 round 1a, *Sandbox the agent frontends*)
- **[PT-49]** **a name pattern that ends in `$`:** Python's `$` also matches before a trailing newline, so
  `re.match(r"^agent-[0-9a-f]+$", "agent-ab\n")` accepts the name, and a path or a one-line reply
  built from it gets a second line. Use `fullmatch` or `\Z`, and give the refusals a name with a
  trailing newline (G3b round 1b, *Sandbox the agent frontends*)
- **[PT-50]** **a time limit tested with a short real limit against a stub that sleeps:** the verdict depends
  on the machine's load, and the mutant that drops the limit is killed only by the outer guard of
  the case. Give the code a seam for the wait, let the case inject one that raises the expiry and
  records the `timeout` it gets, and assert the kill on that record (E5n1 round 1, *Sandbox the
  agent frontends*)
- **[PT-51]** **a signal disposition tested only through a signal sent at the right moment:** an inherited
  `SIG_IGN` and a handler restored after a child are process state, so a stub can read them with
  `signal.getsignal` and a case can compare them before and after, with no race. Start one case
  with the signal ignored, before the `exec`, and assert each branch on that state (E5n1 verify 2,
  arbitrator, *Sandbox the agent frontends*)
- **[PT-52]** **a value that a repository adds to a list that git reads from every configuration scope:** git
  asks the credential helpers in configuration order, the system and global ones first, and stops
  once a helper gives a username and a password, so a helper set with `git config` in a repository
  never runs where a global helper such as Git Credential Manager answers. An empty `helper` line
  resets the list: write it first, and check the order with a probe that has a global helper
  (git 2.54.0; E5n2 finish, verifier, *Sandbox the agent frontends*)
- **[PT-53]** **a socket read bounded per `recv`, not as a whole:** `settimeout(LIMIT)` before each `recv`
  lets a client that sends one byte per interval hold a one-at-a-time server for as long as the
  size limit allows, so "at most `LIMIT`" is false. Set one deadline for the whole read, give each
  `recv` the time that remains, and test it with a fake connection and an injected clock (G3a
  finish, arbitrator, *Sandbox the agent frontends*)
- **[PT-54]** **a client that reads a reply inside `try … except OSError: return None`:** a server that
  replies and closes with part of the request unread makes Linux send a reset, so the client's
  next `recv` raises `ConnectionResetError` and the reply it already read is lost; macOS keeps it.
  Keep the bytes read before the error, and run the case on Linux (G3a round 1, *Sandbox the agent
  frontends*)
- **[PT-55]** **a process outside the sandbox that runs `git` in a repository the sandboxed side can write:**
  git reads the config of a `.git` that holds `commondir`, and of a directory renamed to `.git`,
  neither of which a write deny on `.git/config` covers; `core.sshCommand`, filter drivers, `url.*`
  and `include.path` then run commands outside the sandbox. Refuse `commondir`, read the config
  with `--no-includes` against an allowlist of keys, and set `GIT_ALLOW_PROTOCOL` (G3a finish,
  arbitrator, *Sandbox the agent frontends*)
- **[PT-56]** **a check of one repository's config, then a `git` that finds its repository itself:** where the
  checked `.git` is no repository, git walks up to a parent whose config no check read, and with a
  ceiling it takes the `cwd` as a bare repository. Pin the repository with `GIT_DIR` on every call
  and drop an inherited `GIT_WORK_TREE` and `GIT_COMMON_DIR`; `GIT_CEILING_DIRECTORIES` does not
  close it (G3a verify 3, *Sandbox the agent frontends*)
- **[PT-57]** **a check of a path that the sandboxed side can rename, before a reader outside opens it:** the
  sandbox lets a rename move the checked `.git` away and put another in its place between the check
  and the read, and a pin by path does not stop it. No check closes the race; read from a copy that
  the outside process owns, or deny the rename, and probe the rename inside the sandbox, never in a
  plain terminal (G3a verify 4, *Sandbox the agent frontends*)
- **[PT-58]** **a setting rendered from a store at install time, for a launcher that reads the live store:**
  a store entry added or replaced after the install reaches the launcher under the install's
  snapshot, so a text's "at worst" case for a later entry can miss the worst. State what the stale
  snapshot gives for an added and for a replaced entry, and test the renderer with fewer entries
  than the launcher exports (K1b round 1a, *Sandbox the agent frontends*)
- **[PT-59]** **one list of inject hosts shared by several credential variables:** a substitution keyed by
  host swaps every variable whose list matches, so one forge's token reaches another forge. Give
  each variable only its own hosts, or state the exposure where the limits are listed (K1b, the
  verifier before round 1, *Sandbox the agent frontends*)
- **[PT-60]** **a refusal list of reserved variable names for a user's variable that the sandbox masks:** a
  list of only the variables that the part itself masks admits the ones that the launcher sets or
  removes and the ones that the sandbox sets, such as `PATH`, `HOME`, git's `GIT_CONFIG_*` and the
  proxy and CA variables, and masking one of them breaks the box. Derive the list from what the
  launcher and the sandbox set, in upper and lower case where a name has both, and test one of each
  (K2a round 1, *Sandbox the agent frontends*)
- **[PT-61]** **a reserved prefix written with its separator:** `AGENTBOX_` does not cover the bare
  `AGENTBOX` that the launcher sets, and masking that one variable switches off every guard that
  reads it. List the bare name beside the prefix, and test it (K2b round 1, *Sandbox the agent
  frontends*)
- **[PT-62]** **a read allow derived from a path that the user names for one file:** where the path is a
  directory, the allow opens its whole tree. Refuse a path that is a directory or a link to one,
  and test both and a regular file (K2b round 1, the advisor, *Sandbox the agent frontends*)
- **[PT-63]** **a probe whose expectation is fixed while the part makes its premise conditional:** a check
  that expects `allowed` because a shipped list always granted the read reports a mismatch for a
  correct configuration once the grant depends on the user's input. Derive the expectation from
  the rendered file that the tool reads, and test both forms (K2b finish, *Sandbox the agent
  frontends*)
- **[PT-64]** **a snapshot of printed output that pins names the compiler generates:** a Lean `#print` of a
  definition under `#guard_msgs` printed the auxiliary names `_proof_1` and `_proof_2`, so a
  change of the proof alone changes the snapshot, with no change of the statement. Decide in the
  spec which printed blocks may hold generated names, and name each such block in the pull
  request (K, *a plan that registers the claims of formal project notes*)
