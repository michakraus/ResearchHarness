# The edge catalogue

The edges that critics found after round 1, by kind of part. `plan-parts` writes a part's *Decided
at the edges* from this list, one line per edge with its answer. The round-1 critic,
`julia-critic`, `python-critic` or `part-critic`, probes every edge of the part's kind that the
section does not decide.

**An entry on a magnitude applies inside the range that the clause states.** Such an entry names an
extreme scale, a subnormal input, an overflow or an underflow. `NaN` and `Inf` apply always, and so
do a zero, an empty and a one-element input. Where a clause states no range, probe it at ordinary
magnitudes and at `1e±8`, and at no subnormal or overflowing input.

**An edge that a later round finds joins this list.** After a loop, the dispatcher adds each class
of a *found late* defect that is not here yet, in one line, with the part that found it, through a
pull request to the harness, as step 6 of the build-part skill says; after the merge, the user's
`harness update --apply` installs it.

**Contents**

- [Every part whose code takes numbers](#every-part-whose-code-takes-numbers)
- [A part that predicts what another tool reads or does](#a-part-that-predicts-what-another-tool-reads-or-does)
- [A numerical method](#a-numerical-method)
- [A type or an interface](#a-type-or-an-interface)
- [A tool that reads files or a tree](#a-tool-that-reads-files-or-a-tree)
- [A step that runs a user's script](#a-step-that-runs-a-users-script)
- [A lint cleanup](#a-lint-cleanup)
- [A migration of tests or of text](#a-migration-of-tests-or-of-text)
- [A port of formal proofs](#a-port-of-formal-proofs)

## Every part whose code takes numbers

The first two classes below recur in every kind of part, and a critic finds them one input per
round, each fix meeting the next input of the same class. **`plan-parts` decides both at plan
time**, in *Decided at the edges* of every part whose code takes a number, an array or an element
type, whatever its kind: one line per input below, with the answer and the test that holds it.

- **an element type that is not a concrete floating-point type:** an abstract `T` (`Any`, `Real`,
  `Number`), an `Integer` and a `Bool` input. Decide for each the result type, or the
  `ArgumentError` that refuses it, and test each with an empty and a non-empty input. A result
  type predicted from `T`, such as `typeof(one(T) / 1)` or storage of type `Matrix{T}`, fails for
  an abstract `T` where the base promoted (T, *a Runge–Kutta diagnostics plan*; the entry in *A
  type or an interface*)
- **a non-finite or an empty input, and an input at an end of the range:** `NaN` and `Inf`, an empty
  and a one-element array, and a scale at both ends of the range that the clause states, by a factor
  that is not a power of 2, in each precision the part claims. Decide for each whether the code
  returns a value, a status or an error. Form each product, square and norm so that it overflows
  only where its result does: scale before the product, or call `hypot` or `LinearAlgebra.norm`,
  not a hand-written sum of squares. Test each one at both ends of the range (SK, DK and CO, *the
  extensions of the solver package*; VC, the solver package; M2, *a particle remapping plan*)
- **a test that asserts distinct values from `hash`:** run it on the lowest and the newest supported
  Julia. On 1.12.7, 64 seeds gave 51 and 55 distinct noise vectors; on 1.13.5 all 64 (A, *the
  redesign of the optimiser package*)
- **a table of reference results whose rounding-sensitive cells are found by moved starts only:**
  four `Float32` cells differed on another Julia version or processor, and no moved start flagged
  them. Add runs with rounding noise inside the solve, and test the content of each perturbed run,
  not their number (A, *the redesign of the optimiser package*)

## A part that predicts what another tool reads or does

A guard, a renderer that passes source text through, a strict parser that stands in for another
reader: each gap between the copy and the original is a defect, and each critic round finds a
neighbour of the last one. Decide the design before the build, in *Decided at the edges*:

- **the design: fail closed or canonical re-emission, never emulation.** Refuse every input the
  code cannot read for certain, or write the value in a form whose reading is certain, such as a
  JSON string in YAML. A spec that makes the code mirror another tool's parsing is a `decision`
  part (O1 and O2, *Unify the agent configuration*; part B, *Unify the test suites*)
- the closed set of inputs the code accepts, written as a grammar or a list; everything else is
  refused with its line
- the reader the tests compare against: the other tool itself, run on the case, where it can run
- a closed grammar that fails closed but is narrower than the tool that reads the value: real
  values of that tool are refused, such as a Bedrock model ID with `:` or a Vertex one with `@`;
  list the other tool's real value forms in the grammar's cases (N3 verify 2, *Unify the agent
  configuration*)
- a probe that names the version of the tool's CLI, while the run it measures used another build:
  read the version from the run's own record, such as a transcript's `"version"` (X, *Unify the
  agent configuration*)
- a configuration key moved onto an entity that holds more roles: whatever a renderer attaches to
  the key's entity now reaches every role, such as a round-1 council preamble in the verify critic.
  Grep the renderers for the key's consumers (X, *Unify the agent configuration*)
- test fixtures of another tool's output written from memory of its format: record them from the
  tool and strip the private fields; keep synthetic ones only for shapes the tool cannot give on
  demand. A recording that starts a nested `claude -p` is the user's to run, because the auto-mode
  classifier refuses it (Q round 1, *Unify the agent configuration*)
- a filter on the tool name tested only with an event that lacks the input the filter guards: a
  `read` event with no `command` passes with or without the `shell` filter; give the other tool's
  event the guarded input (W1 round 1, *Unify the agent configuration*)
- a case meant for one guard that an earlier check stops first: `sed -i` never reaches
  `no-shell-file-write.py`; give each guard a case that only it refuses (W1 round 1, *Unify the
  agent configuration*)
- **a case meant for one guard that a *later* guard now also catches, when both raise the same error
  type:** a fix adds an `isempty` guard after a two-times guard, and a one-time input trips the new
  guard with the same `ArgumentError`, so an `isa ArgumentError` test passes whether or not the
  two-times guard is dropped, and a named mutant that the test caught survives (P25 verify 2,
  *Rewrite the reduced basis packages*). **Assert the refusing guard's own phrase, not the type
  alone.** The mirror of the entry above: there an earlier check hides the case, here a later one
  hides the mutant. The ast-grep rule `test-throws-bare-type` finds a bare type under `test/`
- **a guard's phrase that a library error also writes:** Base's matrix-product `DimensionMismatch`
  says "a matrix of size …" too, so a test that asserts that phrase as a substring passes when the
  guard is removed and a later `mul!` raises, and the mutant that drops the guard survives. A phrase
  that a spec or a ruling prescribes binds the same way. Assert the guard's whole message with an
  anchored pattern (`r"^…$"`), add a case that the pattern matches no message of the library
  (matrix product, broadcast) and not the other guard's message, and print the library's messages
  before a phrase enters a spec. The refinement of the entry above: the phrase must be one that only
  the guard writes (A verify 2, *Implement multi-modal symplectic autoencoders*)
- **a short expected value asserted as a substring of a line that also holds temporary paths:**
  `"x" in out` passes when a tempfile name holds an `x`, about one run in five and every run under
  such a `TMPDIR`, so the mutant that drops the name from the line survives by chance. Assert the
  whole line, or use a value that no generated path can hold (G3b round 1a, *Sandbox the agent
  frontends*)
- **a refusal message that names several values, tested on a case where two of them are equal:** a
  message can name the outer scale and the march's scale, and a test at `χ = 2` matches either, so a
  mutant that drops one of the two sentences survives; the equal case never separates them. Give
  each named value a different number, and assert each at its own place in the phrase. This binds a
  critic's or an advisor's prescribed case too (P38b verify 2, *Rewrite the reduced basis packages*)
- a live probe whose prompt the model refuses on its own, such as a read of a credential file in a
  subagent: no tool call runs, and the probe measures nothing; probe with a command the model has
  no reason to refuse (W1 clause 6, *Unify the agent configuration*)
- a settings change predicted to leave Claude Code's dialogs as they are: a `git -C` command runs
  sandboxed and is approved unless an `ask` or `deny` names it, so narrowing a `git -C` ask removes
  dialogs whatever `allow` holds (L, round sixty-four P2, *Unify the agent configuration*)
- a check that reads a field the tool fills from several backends, or that the host's own
  configuration reshapes: `git`'s `%G?` is `G` for a trusted OpenPGP or X.509 signature as well as
  an SSH one, and `log.showSignature = true` puts text before the format. Pin the backend and the
  options on the call (`-c gpg.openpgp.program=false`, `--no-show-signature`), and test each
  backend the host can hold (E1 round 1, *Synchronise the machines with chezmoi*)
- a `git` call whose output a check parses, with its options pinned but not its environment:
  `GIT_DIFF_OPTS=--unified=3` overrides `-U0`, and a global `--literal-pathspecs` makes `git` exit
  128 when `GIT_ICASE_PATHSPECS` or `GIT_GLOB_PATHSPECS` is set. Remove from the call's
  environment the variables that override or conflict with its options, keep `GIT_DIR` and
  `GIT_INDEX_FILE`, and test each variable of git(1)'s *Git Diffs* section and each
  `GIT_*_PATHSPECS` variable (J4b finish, *Strengthen the Julia coding layer of the harness*)
- a file path passed to `git` as a pathspec: `git` reads it as a glob, so `src/[a].jl` also matches
  `src/a.jl`. Pass `--literal-pathspecs`, or `:(literal)` on each path (J4b round 1, same task)
- a test that runs a fast program with an `IOBuffer` on its stdin: the program can exit before
  Julia's writer task runs, and `run` throws `EPIPE` at random, more often under load. Give the
  child `devnull`, for example through `read(cmd, String)` (J4b round 1, same task)
- a catch-all `catch` around a load whose failure the step reads as a skip: it also turns an
  `InterruptException` into the skip. Rethrow it (J4b round 1, same task)
- a matcher fix that tries every start and rebuilds the text for each start: the cost grows with
  the square of the word count, and a long line passes a hook's timeout, so a legitimate command
  fails or a padded line gets through. Build the text once and place each literal part with one
  search; add a case that runs the hook as a process with its own timeout on a line of many
  thousand words (G1 verify 3, *Add the Antigravity frontend*)
- a shell line continuation, a backslash-newline, that the word split keeps inside a word: `sh`
  joins `push \<NL>--force` into `push --force`, and a check on the raw word misses it. A join of
  the pair must keep the shell's comment rule: a `#` at a word start ends at the newline, so
  `echo a #\<NL>cat ~/.ssh/id_ed25519` still runs line 2, and a join that ignores this hides the
  line from the check; a `#` inside a word is no comment. Check the raw line and the joined line,
  and refuse when either reading refuses: the union fails closed, where one emulated reading misses
  the forms it does not copy (G1 verify 3 to verify 5, *Add the Antigravity frontend*)
- a fail-open reader reused as a security decision: a parser written to give advice, which lets a
  line through when it cannot read it, decides what leaves a sandbox, so every line it reads
  differently from the shell is an escape. A `#` comment and an ANSI-C quote `$'…'` each hid a
  second command from shlex, and each fix screened one form. Gate the reader with a closed grammar
  that every target shell reads the same way, and keep any other line inside (G7 round 1 to
  verify 2, *Add the Antigravity frontend*)
- a program put first on the `PATH` by a shell start file: it is first only in a shell that reads
  that file. A `zsh -c` reads `.zshenv` and not `.zshrc`, so a shim that `.zshrc` puts in front
  is not the `julia` of a frontend whose Bash does not read `.zshrc`. Check `command -v <name>`
  in each frontend's own shell (M1, *Sandbox the agent frontends*)
- a named mutant whose symptom the spec reasons from another shell: zsh does not split an unquoted
  `$*` unless `SH_WORD_SPLIT` is set, so `$*` for `"$@"` keeps `a b` whole and drops only an empty
  argument, and the spec's `a b` case let the mutant live. Run each shell mutant in the shell that
  reads the code before its `catches:` line names a symptom, and give the case an empty argument
  (G0 build, *Sandbox the agent frontends*)
- a table of a program's options that knows only the `=` form of a valued option: `julia` reads
  `--startup-file no -e 1` as `--startup-file=no`, so a reader that takes `no` for the script
  misses the probe. Run the program on each option with its value in the next word, and give the
  table a case of that form for each member (J7b round 1, *Strengthen the Julia coding layer of
  the harness*)
- a reader of shell commands that takes the first word after a separator for the program: a
  reserved word such as `then`, `do`, `!` or `{` leaves the next word the command name, so
  `for f in a b; do julia -e …; done` hides its `julia`. Skip the reserved words before the program
  and read a group `( … )` or `{ …; }` with the input of the command that holds it (J7b round 1,
  *Strengthen the Julia coding layer of the harness*)
- a file that an installer copies into another repository, where that repository's own gate reads
  it: a hook program that is not in the style of the packages' formatter makes the installed
  pre-commit hook refuse the commit of its own files. Run the target's gate on the installed copy
  in a case (P3 round 1, *Make the Harness enforce strict Python*)
- a map that reuses a source text for a value, keyed by the value: two texts that the merger's
  parser reads as one value can read differently for the file's owner, such as `-0` and `0`, which
  Python reads as the integer 0 and a JavaScript reader as -0 and 0. Reuse a text only where it is
  certain to denote the exact value written, and write every other value canonically (B1 verify 2,
  *Make the Harness enforce strict Python*)
- a second reader brought in to decide such a certainty, whose domain is narrower than the first
  reader's: `Decimal` raises on a float exponent that `json` reads as 0.0, so the check itself
  crashed every merge of such a file. A reader that judges must fail closed: an input it cannot
  read is "not certain" (B1 verify 3, *Make the Harness enforce strict Python*)
- a decision that names a function of another tool from memory: `Base.iskeyword` does not exist
  in Julia 1.10 to 1.14, so the fix round that was to call it stopped, and the user had to choose
  again. Probe each named function with `isdefined` on the floor and the newest version before it
  enters a decision (P6 fix round, *Make the Harness enforce strict Python*)
- a decision that adds an entry with a number, such as a `KNOWN_ISSUES.md` ID: the spec's clauses
  and checks that name the old highest number stay, and the gate and the critic then fail the
  branch on the spec. Grep the spec for the old number when a decision adds one (P6 gate,
  *Make the Harness enforce strict Python*)
- **a callback documented as a function of vectors and called on a matrix:** the code has to guess
  what the caller's function returns for the whole batch, and every guess is another shape — a
  scalar spread over the columns, a `Vector` passed through, a `Matrix` of another precision. Call
  the callback on exactly what its documentation names, one column pair at a time, and build the
  batched result yourself; three critic rounds went into the guesses (D verify 2 and verify 3,
  *Extend the Lagrangian network package with the methods of the literature*)
- **a path check written per segment, with an exemption for one form:** `token is None or rest`,
  added in a fix round, let a final `/` through: a check that a fix adds can regress at its own
  edge. Write the accepted forms as one closed grammar — a start, then `/` and segments that are
  not empty, `.` or `..` — with a matrix of each refusal in each start form, and a mutant that
  restores the exemption (D1 verify 2, *Sandbox the agent frontends*)
- **a list of local listeners filtered on the literal loopback addresses:** a server bound to every
  interface, `*:<port>` in `lsof`, also answers on `127.0.0.1`, and the probe skips it. Map the
  wildcard to `127.0.0.1`, with one probe per address and port, and give the case a `*:<port>`
  line (E4 round 1, *Sandbox the agent frontends*)
- **a number argument checked with `str.isdigit`:** it accepts every Unicode digit, and `int` reads
  them, so `--timeout ٣` runs with 3. Check `isascii()` as well, and give the refusals a case with
  a non-ASCII digit (E4 round 1, *Sandbox the agent frontends*)
- **a deny added to a sandbox's file list and not to the frontends' own read-tool denies:** a
  frontend's read tool runs outside the shell sandbox, so it still reads the file. Add the path to
  each frontend's read deny too, such as `Read(…)` in the settings and OpenCode's
  `guard-paths.json`, with a case per frontend (E5g round 1b, *Sandbox the agent frontends*)
- **a path rule tested only in the spelling that the code compares:** `~/s/` and `~//s` name the
  path `~/s`, and a case with only `~/s` does not tell a string compare from a compare of the
  normalised path, so a mutant that keeps the spelling survives. Give the rule a case in each
  spelling (E5g verify 2, *Sandbox the agent frontends*)
- **a link check on the bind sources of one kind, or below one tree:** `bwrap` follows a symbolic
  link in every bind source, so a check of the read-only binds below `~/Research` misses a
  writable bind below `~/.julia` that another job can replace with a link. Check the source of
  every bind flag below every tree that a job writes, and give each flag a case (D2 verify 2,
  *Sandbox the agent frontends*)
- **a mount point that pins a path against a live writer, computed from the other job's sources
  only:** a pin is a bind source too, so the other job must pin it as well, and a later bind of a
  parent path covers an earlier pin. Compute the pins of both jobs to a fixed point, count a path
  as pinned only while no later bind in the same namespace covers it, and test the closure on a
  list with nested write paths in both jobs (D2 verify 3, *Sandbox the agent frontends*)
- **a rule "at or below a path" tested only strictly below it:** a mutant that drops the equality
  arm survives. Give the rule a case for the path itself, for each path it names (D2 verify 4,
  *Sandbox the agent frontends*)
- **a sandbox profile checked against one platform's rules only:** srt grants rights differently on
  each platform. On Linux a write path is bound writable and so readable; on macOS a write path
  below a denied read gets write but not read, unless a read path lists it. A split of the read
  paths checked against the Linux mount order alone left a write path unreadable on macOS, and
  the boxed `git` could not read the `.git` file it wrote. Model the profile under each
  platform's rules, with each frontend's settings, and give the read and the write of each path
  that the part touches a case (W4, the Mac live test, *Reach the worktree broker under agentbox
  on Linux*)
- **a no-op case whose input already holds what the change adds:** the only case for "the list
  stays as it is where nothing applies" already held the staging directory, so a mutant that
  appends it wherever it is missing passed every case. Give the no-op rule a case whose input
  lacks the added item, and the empty input (W5 round 1, *Reach the worktree broker under agentbox
  on Linux*)
- **a secret held in a shell variable that a caller may have exported:** `token=$(…)` in a bash
  script keeps the export flag of a caller's `token`, so an `exec` or any child after it receives
  the secret in its environment. `unset` the name before the assignment: an `unset` after the last
  use still gives the secret to every child in between. Test with a caller that exports the name
  (E5m, *Sandbox the agent frontends*)
- **a no-prompt flag that covers one prompt route of several:** `GIT_TERMINAL_PROMPT=0` stops git's
  terminal prompt, but `credential fill` still runs `GIT_ASKPASS`, `core.askPass` or `SSH_ASKPASS`,
  which can open a dialog whose answer becomes the secret, and a credential helper can open its
  own, such as Git Credential Manager without `GCM_INTERACTIVE=never`. A set but empty
  `GIT_ASKPASS` stops the three askpass routes (git `prompt.c`); test each route (E5m, *Sandbox
  the agent frontends*)
- **a wrapper that hands a tool a token and removes only the other token variables:** the
  variables that choose the host or the transport still steer the token. gh sends `GH_TOKEN` to
  the host of `GH_REPO` when that host is a subdomain of `ghe.com` or `github.localhost`, and glab
  reads `GLAB_API_PROTOCOL`, `GLAB_SKIP_TLS_VERIFY` and `GLAB_CA_CERT`. Read the tool's own list
  of environment variables (`gh help environment`, `glab config --help`), remove each one that
  names a host, a protocol or a trust anchor, and give each a case (E5n1 round 1a, *Sandbox the
  agent frontends*)
- **a decoded secret written into a line protocol:** a token that percent-decodes to a newline adds
  lines to git's credential reply, such as a second `host=`. Refuse a control character in each
  decoded field, and give the refusal a case with `%0A` (E5n1 round 1b, *Sandbox the agent
  frontends*)
- **a name pattern tested only with names that start outside its class:** `../x` and `-x` fail
  `match` and `fullmatch` alike, so a mutant that drops the anchor at the end survives, and `a.b`
  then reads `a.b.age`. Give the refusals a name that starts inside the class and leaves it later
  (E5n1 round 1a, *Sandbox the agent frontends*)
- **a name pattern that ends in `$`:** Python's `$` also matches before a trailing newline, so
  `re.match(r"^agent-[0-9a-f]+$", "agent-ab\n")` accepts the name, and a path or a one-line reply
  built from it gets a second line. Use `fullmatch` or `\Z`, and give the refusals a name with a
  trailing newline (G3b round 1b, *Sandbox the agent frontends*)
- **a time limit tested with a short real limit against a stub that sleeps:** the verdict depends
  on the machine's load, and the mutant that drops the limit is killed only by the outer guard of
  the case. Give the code a seam for the wait, let the case inject one that raises the expiry and
  records the `timeout` it gets, and assert the kill on that record (E5n1 round 1, *Sandbox the
  agent frontends*)
- **a signal disposition tested only through a signal sent at the right moment:** an inherited
  `SIG_IGN` and a handler restored after a child are process state, so a stub can read them with
  `signal.getsignal` and a case can compare them before and after, with no race. Start one case
  with the signal ignored, before the `exec`, and assert each branch on that state (E5n1 verify 2,
  arbitrator, *Sandbox the agent frontends*)
- **a value that a repository adds to a list that git reads from every configuration scope:** git
  asks the credential helpers in configuration order, the system and global ones first, and stops
  once a helper gives a username and a password, so a helper set with `git config` in a repository
  never runs where a global helper such as Git Credential Manager answers. An empty `helper` line
  resets the list: write it first, and check the order with a probe that has a global helper
  (git 2.54.0; E5n2 finish, verifier, *Sandbox the agent frontends*)
- **a socket read bounded per `recv`, not as a whole:** `settimeout(LIMIT)` before each `recv`
  lets a client that sends one byte per interval hold a one-at-a-time server for as long as the
  size limit allows, so "at most `LIMIT`" is false. Set one deadline for the whole read, give each
  `recv` the time that remains, and test it with a fake connection and an injected clock (G3a
  finish, arbitrator, *Sandbox the agent frontends*)
- **a client that reads a reply inside `try … except OSError: return None`:** a server that
  replies and closes with part of the request unread makes Linux send a reset, so the client's
  next `recv` raises `ConnectionResetError` and the reply it already read is lost; macOS keeps it.
  Keep the bytes read before the error, and run the case on Linux (G3a round 1, *Sandbox the agent
  frontends*)
- **a process outside the sandbox that runs `git` in a repository the sandboxed side can write:**
  git reads the config of a `.git` that holds `commondir`, and of a directory renamed to `.git`,
  neither of which a write deny on `.git/config` covers; `core.sshCommand`, filter drivers, `url.*`
  and `include.path` then run commands outside the sandbox. Refuse `commondir`, read the config
  with `--no-includes` against an allowlist of keys, and set `GIT_ALLOW_PROTOCOL` (G3a finish,
  arbitrator, *Sandbox the agent frontends*)
- **a check of one repository's config, then a `git` that finds its repository itself:** where the
  checked `.git` is no repository, git walks up to a parent whose config no check read, and with a
  ceiling it takes the `cwd` as a bare repository. Pin the repository with `GIT_DIR` on every call
  and drop an inherited `GIT_WORK_TREE` and `GIT_COMMON_DIR`; `GIT_CEILING_DIRECTORIES` does not
  close it (G3a verify 3, *Sandbox the agent frontends*)
- **a check of a path that the sandboxed side can rename, before a reader outside opens it:** the
  sandbox lets a rename move the checked `.git` away and put another in its place between the check
  and the read, and a pin by path does not stop it. No check closes the race; read from a copy that
  the outside process owns, or deny the rename, and probe the rename inside the sandbox, never in a
  plain terminal (G3a verify 4, *Sandbox the agent frontends*)
- **a setting rendered from a store at install time, for a launcher that reads the live store:**
  a store entry added or replaced after the install reaches the launcher under the install's
  snapshot, so a text's "at worst" case for a later entry can miss the worst. State what the stale
  snapshot gives for an added and for a replaced entry, and test the renderer with fewer entries
  than the launcher exports (K1b round 1a, *Sandbox the agent frontends*)
- **one list of inject hosts shared by several credential variables:** a substitution keyed by
  host swaps every variable whose list matches, so one forge's token reaches another forge. Give
  each variable only its own hosts, or state the exposure where the limits are listed (K1b, the
  verifier before round 1, *Sandbox the agent frontends*)
- **a refusal list of reserved variable names for a user's variable that the sandbox masks:** a
  list of only the variables that the part itself masks admits the ones that the launcher sets or
  removes and the ones that the sandbox sets, such as `PATH`, `HOME`, git's `GIT_CONFIG_*` and the
  proxy and CA variables, and masking one of them breaks the box. Derive the list from what the
  launcher and the sandbox set, in upper and lower case where a name has both, and test one of each
  (K2a round 1, *Sandbox the agent frontends*)
- **a reserved prefix written with its separator:** `AGENTBOX_` does not cover the bare
  `AGENTBOX` that the launcher sets, and masking that one variable switches off every guard that
  reads it. List the bare name beside the prefix, and test it (K2b round 1, *Sandbox the agent
  frontends*)
- **a read allow derived from a path that the user names for one file:** where the path is a
  directory, the allow opens its whole tree. Refuse a path that is a directory or a link to one,
  and test both and a regular file (K2b round 1, the advisor, *Sandbox the agent frontends*)
- **a probe whose expectation is fixed while the part makes its premise conditional:** a check
  that expects `allowed` because a shipped list always granted the read reports a mismatch for a
  correct configuration once the grant depends on the user's input. Derive the expectation from
  the rendered file that the tool reads, and test both forms (K2b finish, *Sandbox the agent
  frontends*)
- **a snapshot of printed output that pins names the compiler generates:** a Lean `#print` of a
  definition under `#guard_msgs` printed the auxiliary names `_proof_1` and `_proof_2`, so a
  change of the proof alone changes the snapshot, with no change of the statement. Decide in the
  spec which printed blocks may hold generated names, and name each such block in the pull
  request (K, *a plan that registers the claims of formal project notes*)

## A numerical method

- `NaN` and `Inf` in an input, and at a trial point; a slope of `-Inf` read as descent
- **a non-finite input divided by a coefficient that the Jacobian's automatic differentiation
  carries as a dual number with zero partials:** the quotient rule computes `NaN · 0 = NaN` in
  every partial, so the whole row of the Jacobian is `NaN` and the LU throws (`SingularException`
  from the simple solver package, `ArgumentError` from `LinearAlgebra.lu`), where the residual
  alone would leave the step unconverged and recorded. A box scheme divided a forcing term by its
  cache's `λ::ST`. Divide by the plain value (`ForwardDiff.value`), and run a `NaN` and an `Inf`
  input through the whole solve, not through the residual (I2 round 1, *Revive the multisymplectic
  package*)
- a subnormal input; a result that underflows to zero; an anchor value near `floatmin`
- a scale of `1e±8`, and a scale that is **not a power of 2** — a power of 2 is exact and hides
  round-off
- the other precision: `Float32` and `Float64`; `Float16` where a type parameter admits it
- a mutant that no test can kill in one of the two precisions, because the only value of the other
  type that the test passes there converts exactly — a seed `c = Δ` in `Float64` whose only off-type
  value is `1.0f0`. Name the mutant as caught in the precision that kills it, and say why the other
  cannot (M1b verify 3, *Simplify the optimiser package and the learning package for 0.9*)
- **a precision wider than `Float64` that the base accepts, on a path that the part moves to a
  dependency's routine that only LAPACK types reach:** a local copy that decomposed in `Float64`
  and converted to `T` built a `BigFloat` model; the dependency's operator calls `eigen` in `T`
  and raises a `MethodError`. A spec that decides `Float32` and `Float16` leaves it open, and a
  parallel part's merged test can be the first to name it. List every element type the base
  accepts, wider ones included, and decide each (S3 after the finish, an MHD package's audit plan)
- a first trial step of `Inf`, or above the caller's ceiling; an invalid ceiling
- an empty, a one-element or a zero-width case; the edge of a grid
- **a reversed interval or domain (`lo > hi`) that the base type already accepts:** its steps are
  negative, so a weight such as `√h` throws a `DomainError` and a moment changes sign. Decide in
  the spec whether the part guards it or records it as a known issue of the base type. When
  several parts read the same type, say so plan-wide (L1 round 1a, *a dynamical low-rank plan*)
- a value read out of a live cache and stored beside the solution: it aliases the cache, so every
  stored entry ends up equal to the last one. Copy it, and give the test's fixture a
  step-dependent value so the test can see the difference (C, a package revival)
- **a function that reads tables a cache built from one object, and takes another object of the
  same size as an argument:** it gives a wrong result with no error. A `compute_L!` read the
  gradient tabulations stored in its cache and the weights of its distribution argument, so a
  distribution on another quadrature gave a relative difference of 0.306 and 0.5625, where the
  base gave 0.0. Guard on the identity of what the tables depend on, here the quadrature, with an
  `ArgumentError`, and test an argument of the same size built from another object (A5, *Rewrite
  the reduced basis packages*)
- a tie that round-off decides, for example a safeguard of the form `w <= wprev / 2`
- a square or a product of unscaled quantities, which overflows at extreme scales
- **a relative test `abs(r) <= rtol * bound` whose residual and bound grow from the same
  products:** both overflow to `Inf` together, and `Inf <= Inf` passes the test. A tree condition
  of an order check held for every order-2 tree of a tableau with `floatmax` coefficients, so the
  computed order was 2, and a tableau with `1e200` entries gave order 3 in `Float64` where
  `BigFloat` gave its true order 2. Decide whether a non-finite residual or bound fails the
  condition, and run an overflowing input (B rounds 1a and 1b, *the order diagnostics of a tableau
  package*)
- **a loss reported as a share of a sum that overflows:** where the sum over all terms is `Inf`, a
  finite part of it divided by it is 0, so a report of what a cut drops says "nothing" and its
  warning stays silent. Decide what a non-finite sum reports, and run an input whose single terms
  are finite and whose sum is not (M5c round 1, *the bracket-based methods of a Vlasov solver
  package*)
- **a field reset at the start of a step whose rollback begins later:** a splitting step cleared a
  diagnostic of its state and ran the first substep before its `try`, so a throw there left 0 in
  place of the old value. Another substep stood after the `try` and lost the factors too. Throw at
  every evaluation of the step, not only at one, and compare every field of the state (M2b round
  1b, the same plan)
- one scale formed as a scalar and applied to the whole gradient: `1/(‖R‖‖Y‖)` is subnormal in
  `Float32` once its product passes `1/floatmin(Float32)` and is zero at an extreme `Y` scale, where
  dividing each gradient entry by the two norms on its own leaves every entry finite. Divide per
  entry, and measure the scalar's own threshold before a comment claims it holds (M1b round 1b,
  *Simplify the optimiser package and the learning package for 0.9*)
- **a truncation relative to the largest singular value of a matrix whose rows carry different
  units:** `pinv(S; rtol = 1e-10)` on a Schur matrix whose rows of the zeroth and the second moment
  differ by the scale of `v²` dropped every direction once the velocities were scaled by 100, so
  the remap stopped at `τ = 0` where the base reached `τ = 0.661`. Equilibrate before the
  truncation, and test the step with one row and its right side scaled by a factor that is not a
  power of 2, at both ends of `1e±8` (M2 round 1a, *a particle remapping plan*)
- **an equilibration scale read from a matrix that may be indefinite, or from a companion that
  overflows first:** `sqrt.(diag(S))` throws a `DomainError` where one curvature is negative
  (weights of both signs), and the diagonal of the semidefinite `G |H|⁻¹ Gᵀ` overflows to `Inf`
  while `S` is finite, so `S ./ (d * d')` is 0 and the step is a silent zero. Take the scale as
  the norms of the factor `|H|^{-1/2} Gᵀ`, which `norm` keeps finite, and run a signed input and
  one whose single terms are near `floatmax / 2` (M2 verify 2 and verify 3, the same plan)
- **a row of a `SparseMatrixCSC` read through a generic view, `norm(view(W, i, :))`:** each row
  searches every column, so the scale line costs `O(rows · N)` and took 0.117 s of a 0.126 s step
  at `N_g = 64` and `N = 1e5`, where the base's dense solve took 0.0054 s. Read the columns of the
  transpose, and time the line at two sizes before a PASS: the branch verifier found it after the
  critics (M2 finish, the same plan)
- a counter or a budget that a relative stop cannot end, such as a bracket whose lower end is 0
- **a test of a guard's inclusive bound that runs a real solve at that bound:** a check that
  `maxit = typemax(Int32)` passes the guard ran a Gauss–Newton solve with that budget, which never
  fails fast under a regression that stops convergence; under one mutant it ran for 26 minutes.
  Test the bound with a call that the guard, or an error raised before any evaluation, ends, and
  give every solve the budget its scenario names (A, *a remap-fit plan*)
- an aggregate whose value depends on data the case set does not name: an accuracy whose error count
  is floored rather than halved agrees with the halved form on every fully labelled case, and moves
  its value on a sample that carries no label. Name that input in the decided edge, and keep the
  arithmetic the base used (M6 fix 1, *Simplify the optimiser package and the learning package for
  0.9*)
- a status that hides a failure, such as *stalled* for a large increase
- **a return that substitutes an earlier iterate for the one the last step reached, with that
  iterate's whole status:** a least-squares solve of the solver package kept a stationary step
  start `x_k` when the step left it, and returned `x_k`'s status, so it dropped the solve-wide
  counters that the discarded step added — the `step_failures` of a failed line search with a
  decreased merit, and the `promoted` flag — where the `SolverStatus` docstring says
  `step_failures` counts every step-rule failure of the solve. Three critic rounds missed it; the
  branch verifier found it after the PASS. Take the fields that describe the iterate (the
  iterations, the residual norm, the step norm, the diagnostics) from the iterate returned, and the
  solve-wide counters from the status after the discarded step, and test each counter on that
  return (S, *a remap-fit plan*)
- a finite-difference reference whose error the check divides by a quantity that can approach zero
  across draws: no fixed-step `Float64` difference meets a relative bound on every draw there, and
  the reference must be taken in `BigFloat` at a small step. Measure the reference's own error over
  the seeds before a tolerance is claimed (E verify 2, *Extend the Lagrangian network package with
  the methods of the literature*)
- a reference solved by the same method from the same start as one of the variants it measures:
  the variant runs through the reference's iterates, and where the step that meets the variant's
  tolerance also meets the reference's, both stop at one iterate and that row's error is exactly
  `0.0`, an identity that a table reads as agreement. Measure the row at a second size, where the
  reference takes more steps, before the table or a comment states it, and write the note beside
  the table (BB, *Design the solver package*: `0.0` at `n = 256`, `6.3e-11` at `n = 64`)
- a scale by the largest absolute entry, tested only on vectors whose largest entry is positive:
  `maximum(u)` in place of `maximum(abs, u)` survives, because it drops every point whose largest
  entry is 0 and whose other entry is negative. Add that point to the case set (E verify 3, the
  same plan)
- a minimiser near an end of the bracket, where a safeguard on the interpolated step falls back to
  bisection (K13, round 5 of the loop benchmark)
- a bracket a few ulps wide, where the interpolated or bisected step rounds to a step already
  tried: the search evaluates one step twice, in 2 of 20 000 random `Float32` lines and in none in
  `Float64`; one of them took 21 trials at 20 distinct steps. Decide whether a repeated step ends
  the search, and probe merits that oscillate below their round-off (C round 1b, *Redesign the
  optimiser package*)
- a near-quadratic merit, where the cubic coefficient of an interpolation is round-off and the root
  formula cancels (K7, round 5)
- a merit equal to `φ(0)` at two trials, and a merit that is not monotone, with `φ(α) = φ(0)` at a
  large step and a decrease at a smaller one: a stop on equal merits returns *stalled* where a
  decrease exists (K10, round 5; the C1 replay of l14)
- a stationary point that is a maximum, which a test of the slope's sign accepts; a test on a convex
  merit only does not show it (K12, round 5)
- a bit-for-bit comparison of a floating-point expression across two compilation contexts,
  architectures or Julia versions: the compiler may contract `muladd` or reorder a reduction in one
  context and not the other, so the result differs by a few ULPs when every operand is bit-identical
  (L-a verify 2 and 3, L-b verify 2 and 3, *Design the solver package*). Differences of one or a few
  ULPs (at least up to `8 ulp`, `8 * eps(real(T))`) are acceptable and never block. Write every
  operand out of a kernel whole and compare those exactly, and compare the result at an ULP bound of
  at least `8 * eps(real(T))` — a wide tolerance on the result alone hides a corruption of an
  operand that reaches only it.
- a solver swap that changes the quantity a tolerance bounds: the old solver tested `maximum(abs, F)`
  where the replacement tests `‖F‖₂`, so the same `abstol` is now stricter and rejects a solve the
  reference accepted (P44, *Rewrite the reduced basis packages*)
- an exception raised by the model inside the solve, which reaches the caller instead of the solver's
  own residual-and-iteration error, so the solve's failure contract does not cover it (P44, *Rewrite
  the reduced basis packages*)
- a complex element type where a norm feeds `maximum` (no `isless` on `Complex`), or where a buffer
  of the element type adds in another order than the real reduction it replaces, so a halving count
  shifts at a threshold (G8, the verifier after verify 3, and verify 4)
- a singular input to an in-place LAPACK call that ignores `info`, where the `\` it replaces raises
  `SingularException` (G8, the verifier after verify 6)
- a value check weakened from `==` to `rtol`, which leaves alive a mutant of an input such as the
  norm; keep a direct check of that quantity (G8, verify 5)
- a `Float32` precision row whose fixture builds its scale as a `Float64` literal: the input is
  promoted, so the row measures the other precision, and every figure taken from it describes the
  promoted path — the check 3 ratios quoted in a CHANGELOG named a `Float64` input under a
  `Float32` heading. Convert the scale to `T` and assert `eltype(C) === T` in each input set
  (M4, *Simplify the optimiser package and the learning package for 0.9*)
- an untimed warm-up of a device measurement that is not synchronized, so the device's unfinished
  work lands in the first timed sample: synchronize the warm-up exactly as every timed call is
  (M4, *Simplify the optimiser package and the learning package for 0.9*)
- a docstring that states a kernel's guarantee without the domain its rows cover, such as the
  sizes and the scales: it reads as universal, while elimination overflows outside them. Name the
  tested sizes and scales in the contract, and where it fails (M4, *Simplify the optimiser
  package and the learning package for 0.9*)
- a docstring signature rewritten when the type alias it named goes away: the new spelling can be
  wider than the methods it documents, as `DataLoader(data::NamedTuple{(:q, :p)})` was for methods
  that require one array type. Compare each rewritten docstring signature with the `methods` it
  heads (B1, *Move the Hamiltonian and Lagrangian networks out of the learning package*)
- a bit-for-bit pin recorded from the parent commit whose value passes through a LAPACK
  factorisation of a seeded draw, such as the QR of a `StiefelManifold` initialisation: OpenBLAS
  0.3.29 (Julia 1.12.7) and 0.3.30 (1.13.2) give the same `randn` and different last bits of the
  orthonormalised weight, so the pin holds on the Julia that recorded it and reddens the floor
  suite. Record such a pin on both versions, and set the leaf to a fixed, exactly orthonormal
  matrix before the pinned pass (M5, *Simplify the optimiser package and the learning package for
  0.9*)
- **a reference table of solver outcomes recorded on one machine and compared exactly on
  another:** OpenBLAS picks its kernels by CPU, so a factor differs in its last bits between an
  Apple ARM and an x86 runner, and between two x86 runners. A cell on a knife edge turns those bits
  into another return code, or an iteration count off by up to 100: a stopping test or a
  line-search acceptance decided on a few ulps, or a full-step orbit that is chaotic. A few-ulp
  tolerance on the outcome cannot help. Rerun each cell with its start, its residual and its step
  moved by a few ulps on the recording machine, mark the cells that move, compare only the others
  exactly, and read the first CI run on every runner before the critic (AT round 1, *Design the
  solver package*: 42 of 1206 cells on the x86 runners, 40 of them moved by a 1–4-ulp
  perturbation against 3 of 100 controls)
- **a test cap on a measuring tool's own floor, set from the largest value that one machine
  recorded:** the floor of a finite-difference oracle at an ill-posed fit scattered ×16 across the
  CI matrix on the base (4.29e4 to 7.06e5 in units of `eps · scale`), and the cap sat at 1.4 × the
  macOS value. A port that moved the fit by counting steps in place of trials gave 1.07e6 on one
  x86 runner and 6.2e5 on another, after both critics and the local suite passed. Before the
  critic, read the cap's quantity from the `@info` records of every job of the base's last CI run,
  and set or keep a cap only with a stated margin over that spread (MSI1 round 1, *Port the solver
  consumers to the solver package*)
- **a control of a seeded problem generator asserted over the whole generated set, when the set
  also holds fixed entries:** an assertion that a drawn quantity varies, such as a degree, a cell
  count or a quadrature count per direction, passes when the draw loses a value that the fixed
  entries supply, and a mutant that pins the draw survives. Two fix rounds closed the critic's
  reproducers one at a time. Split the set into its drawn and fixed entries, assert each drawn
  control as an equality with its full range over the drawn entries in each direction, and assert
  the fixed entries exactly (R0, *Revive the multisymplectic integrator package*)
- a test of a decided threshold brackets it with one case on each side within about 25 %, and the
  builder runs the mutants at half and at double the threshold (part G, *Implement multi-modal
  symplectic autoencoders*)
- **a penalty built on a determinant of a matrix that can be singular:** ChainRules' `det` rule
  computes `inv(A)`, so the parameter gradient throws `SingularException` at the very point the
  penalty pushes away from, while the value there is finite. Give the determinant a cofactor
  pullback, assert a finite gradient at the singular point, and test the cofactor's sign,
  orientation and seed on a non-symmetric matrix (C round 1, *Extend the Lagrangian network package
  with the methods of the literature*)
- **a new default that reads a higher derivative of the network:** it reaches an overflow that the
  old default never did, and tests of other parts that pass on their fixed seed become
  seed-dependent; a `softplus` Hessian in `Float32` was not finite on 28–64 of 200 seeds per call
  shape. Sweep each call shape over many seeds at the test's own sizes, and assert a finite gradient
  beside any `!all(iszero, …)`, which a `NaN` passes (C verify 4, same task)
- **a clause that asks a difference of two nearly equal numbers to keep its relative accuracy:**
  `softplus(x) − x` against `exp(−x)` at `x ∈ (20, 30)` cannot be met, because the correctly rounded
  `softplus(20f0)` is exactly `20f0` and the `Float64` sum rounds the low bits away — no
  implementation fails it, so the critic fails the *part* instead. State the accuracy of the value
  itself against a `BigFloat` reference, and keep the far end of the domain in the tuple (A2 round 1,
  *Extend the Lagrangian network package with the methods of the literature*)
- **a ruling that changes the design, applied without re-running the named mutants:** the kill map
  of a spec is a measurement, and a new form changes which test the mutant fails in or whether it
  fails at all; registering `softplus` as a symbolic primitive left MU1 alive in the sweep whose
  `catches:` named it. Re-run every named mutant against its named check before the next round, as
  for a written spec, and amend each `catches:` line the ruling touched (A2 verify 2, same task)
- **a recording fake that stores one property of its arguments:** a recorder that stored `eltype`
  could not see that its caller passed `n × 1` matrices where the contract names column vectors, so
  the mutant that did so survived the whole file. Record the property the clause constrains
  (`ndims`, a size, an order) beside the type, and assert the count of calls (D verify 3, *Extend the
  Lagrangian network package with the methods of the literature*)
- **a test deleted because a defect called it a tautology, on a claim nobody exercised:** a critic
  said `fieldtype(typeof(ansatz), :u) === typeof(ansatz.u)` "can never fail for any struct", a brief
  passed the claim on under a "verified by the dispatcher" header, and the builder deleted it. With
  the field declared `u::U` the two sides agree; with `u::Function` they do not, so the deleted pair
  was the only check that caught a mutant of the declaration, and the loop left beside it —
  `isconcretetype(typeof(f))` — was the tautology. Run the mutant of `src/` the test is meant to
  catch, cold, before a brief orders a deletion, and keep the test unless that mutant SURVIVES with
  it in place (G verify 2, *Revive the multisymplectic package*)
- **a trace basis whose boundary condition silently shrinks the space its coupling's corner rule
  assumes:** a network ansatz built its trace basis with `Dirichlet()` while the multiplier coupling
  drops the first and last space function as corner functions — a rule written for `Free()`. On the
  Dirichlet basis it dropped two interior functions instead, so the bottom multipliers spanned 4 of
  the 6 dimensions at `degree = 3`, `ncells = (2, 5)` and **none** at `degree = 2`, `ncells = (3, 2)`,
  and no test noticed: the count was pinned against a basis of the same kind. Build the basis the
  coupling's own rule assumes, and pin the multiplier count against a basis of a stated boundary
  condition rather than against "the same degree and cells" (F, review of PR #44, *Revive the
  multisymplectic package*)
- **a device test whose pinned vendor status differs on the local stack:** `test/devices/metal_vendor.jl`
  asserts `F_neg.info == -2` and this machine's Metal 4.1 / macOS 27.2 returned `3`, on the branch and
  on a `git archive` of the base alike, while CI's `Metal` job passed at both heads. A device
  assertion that fails in the full suite is measured on an exported base tree and against the head's
  `Metal` job before it is called the part's; the round's record names it (AX and BA round 1, the
  solver package)
- **a cell of a comparison table labelled from the plan and not from the call it records:** a
  benchmark that writes each cell's method from the pairing table keeps a correct label when an
  adapter passes another solver, another line search or another linear solver, so every verdict
  reads as consistent and a wrong pairing never shows. Build the label from the objects that the
  adapter passes to the call, and give each adapter a mutant that swaps one of them (Y1 round 1,
  *Design the solver package*)
- **a verification test that reads a hypothesis at a point, or trusts a user-supplied derivative on
  the box:** an interval Newton test decorated `F` at the box centre and `J` on the box and never
  `F` on the box, so with the automatic-differentiation Jacobian a discontinuous `F`
  (`x + floor(x) + 1/2` at `0`) certified a box with no root; with an analytic `J` that is not the
  Jacobian of `F` a false certificate is possible by construction. Read every hypothesis of the
  theorem from `F` on the whole box, and never read the user's derivative; add a discontinuous `F`
  and a neighbour search (`round`, `mod`, `trunc`, `ceil`, `sign`, `hypot`, `max`, `min`) to the
  round's probes (VC verify 2, the solver package)
- **a literal element-type tuple that the repository's own matrix check refuses:** a fix wrote a
  literal tuple of element types in a test loop header, and `test/quality/matrix.jl` flagged it.
  The fix builder and the critic ran only the part's test file, so only the full suite saw it: the
  round ended with a critic PASS and a failed suite. Loop over the shared element-type constants,
  filtered where a type does not apply, and run the repository's quality files with the part's
  test file in every round that edits a test header (CH verify 2, the solver package)
- **a check of the whole of `src/` placed in the mirror file of one source file:** a source scan
  in `test/<path>.jl` runs under `run-tests.jl … affected` only when a file of `src/<path>`'s
  directory changes, so a change elsewhere in `src/` that breaks the scan passes every affected
  run. Put a whole-source check under `test/quality/`, which `affected` adds on any `.jl` change
  (part G, a package audit plan)
- **a mutant of a quality check run with `mutate.jl --warm`:** the warm mode leaves every file
  under `test/quality/` out of its coverage runs and its warm runs; only a cold run runs it. A
  mutant whose lines the coverage lists and no other unit runs is NO-COVERAGE and never runs, so
  the quality check that catches it never sees it. Run a quality check's mutants with `--list`
  (part G, a package audit plan)
- **a host-factor routing that moves the last bits of a solve, checked against the part's own test
  files and the regenerated reference only:** other parts' tests pin outcomes that read the same
  factor — an iteration bound (AF Check 6: RASPEN `<= 6` gave 7) and a set of cells that return
  SUCCESS (AU Check 1b: the regenerated reference dropped a cell from it) — and only the full suite
  runs them. Two rounds failed on them after the kernel had no defect left. Regenerate the
  reference first, run the full suite on that head in the same round, and search the tests for
  counts and cell sets that read the changed solver's outcomes before the critic (RL round 1 and
  verify 2, the solver package)
- **a widened exponent that a reader outside the part takes as one power of two:** a fix let a
  factor's scale exponent go below `-emax` for a subnormal matrix, and an elimination helper
  outside the part's scope built `ldexp(one(R), -e)` from it, which is `Inf`, so the solve returned
  NaN where the base was finite. The critics judged the files of the part and passed it; only the
  verifier's read of the field's other readers found it, after the PASS. Before round 1, list every
  reader of a field or a return value whose range the part widens, and probe each one at the new
  ends of the range (SN finish, the solver package)
- **a homotopy or a blended residual whose two terms scale differently:** the fixed-point form
  `λ F(x) + (1 − λ)(x − x₀)` mixes a term that scales with `F` and one that does not, so `F → s F`
  moves the path, and at `s = 4√floatmax` its corrector stalled. A normalisation by
  `σ = ‖F(x₀)‖∞` made it invariant under `F → s F` but not near a root, where `σ` goes to zero and
  every start a few ulps from the root stalled; `σ = max|J(x₀)|` passed both. At a subnormal scale
  `s` the homotopy still missed a root that the plain Newton solve reached. Decide the
  normalisation in the spec against the scale row, a subnormal scale and a start within a few ulps
  of the root, and test all three (CO round 1, verify 2 and verify 3, the solver package)
- **a start at a fold of the path's parameter:** a continuation from `x₀` where `H_x(x₀, 0)` is
  singular has a singular bordered system along `e_λ`, so "λ increasing" picks no orientation; the
  cubic `x³ − 3x − 5/2` from `x₀ = 1` returned `STALLED` with no step, a case that no clause
  decided, and the verifier found it after the PASS. Decide in the spec what a start at a fold
  returns, and test a start exactly at one (CO finish, the solver package)
- **a member solver whose default stop is relative to the first residual alone, run from a start
  already at round-off:** with `f_abstol = 0` and `f_reltol = √eps`, `Newton()` returned
  `STALLED` from all 289 starts within 8 ulps of a linear root, because `‖F(x₀)‖` is itself
  round-off and no step reduces it by `√eps`; a composite method that runs it as its last
  corrector inherits the stall. Test the member and the composite from a start within a few ulps
  of the root (CO verify 2, the solver package)
- **a solve whose relative stop is measured against a start residual that the state's scale
  inflates:** an implicit-midpoint substep set `f_reltol = tol` beside `f_abstol = tol ‖y₀‖`, and
  started from an explicit-Euler predictor. With the state scaled by `1e8`, the predictor's
  residual reached about `5e17 ‖y₀‖`, so the solve returned `SUCCESS` at `‖R‖/‖y₀‖ = 19.5`. The
  step raised no error and moved the `L²` norm by a factor of about `5e12`, while `3e8` threw as
  decided. Decide in the spec which stop a `SUCCESS` must meet, and test a scale between the
  decided extremes where only the relative stop is met (S1c2 round 1b, the solver package)
- **a record that one step writes for the next step, read by no test:** a refactor moved the
  writes of the forcing record into a helper. The next Newton step's Eisenstat–Walker term reads
  that record: the step count, the previous residual norm and the linear residual. Three mutants
  that deleted or misdirected those writes survived every test, because each test ran with a fixed
  forcing term and so read none of the fields. A final status cannot show a stale record that only
  changes the next inner tolerance. For every field that a step writes and only a later step reads,
  run two steps or more with a consumer that reads it, and compare the later step's value with one
  computed by hand from the earlier step's record (KM verify 2, the solver package)
- **an order that a page states for a whole family, where the members differ:** a branch added a
  linear-order test that asserts `2s` for Lobatto IIIF and IIIF̄ and `2s−2` for IIIG. The audit
  page's sentence "the construction gives linear order 2s" stayed, both critics passed it, and a
  review bot found it after the pull request opened. When a branch asserts an order per member,
  grep every page for the family's name beside "order", and check each sentence member by member
  and for which order it states, classical or linear (H fix 3, *a stability-diagnostics plan*,
  the integrator package)
- **the arithmetic that a fix adds, judged only against the reproducer it closes:** a fix that
  rescales, lifts or guards a value writes new quotients, products and exponent shifts, and these
  reach extreme ranges that the reproducer does not. An exponent shift added against a `Float16`
  overflow in BiCGStab formed `α / ω` and `ω` before the shift, so the overflow moved two lines; a
  subnormal lift of the right-hand side ignored pivot growth and returned `x = 0` with SUCCESS where
  the base was exact; an alias guard missed an overlapping view. In one week CodeRabbit found a
  defect in the fix commit itself on ten pull requests, each after the verify critic had passed the
  fix. Probe every expression that the fix adds on *Hostile inputs* in `evidence.md`, in each
  precision the part claims, as round 1 probes a new line, and compare it with the base on the same
  input (KM, SN and S4 after the pull request opened, the solver package)
- **a datum that the method accepts in several forms, tested in one form per option:** a
  continuation took its parameter datum as a vector, a callable or an in-place map. The callable
  skipped the parameter map, so a mapped homotopy reached a wrong root with SUCCESS; a map that
  mutated and returned one vector left the end parameter pointing at its last value; a callable that
  returned a CPU array failed under a device iterate. Each form passed its own testset. List the
  forms that the signature accepts and the options and back ends that read the datum, and run each
  form through each of them, with a check of the result, not only of the absence of an error (CO
  after the pull request opened, the solver package)
- **a rejection sampler whose acceptance region a parameter can empty or shrink:** a draw of
  `|v| ≤ V` from a normal never returns at `V ≤ 0` and does not finish at `V = 1e-12`, so the box
  guard that runs after the draw is never reached. Check the parameter before the draw, and refuse
  a parameter whose acceptance probability falls below a stated floor (I rounds 1a and 1b, *a
  rework of particle-remapping examples*)
- **a guard computed from a quadrature on a fixed number of cells:** a midpoint rule on 10 000
  cells over `[-V, V]` misses the mass of a normal for `V ≳ 4e4`, so a floor on that mass refuses a
  box the sampler takes at once. Run a guard's input at both ends of its range, the large end too
  (I verify 2, the same plan)
- **a step count converted to `Int` from a floating-point input:** `Int(T/Δt)` throws an
  `InexactError` for `T = 1e20`, not the part's `ArgumentError`. Bound the count before the
  conversion (I round 1b, the same plan)
- **a scalar parameter checked before its conversion to the element type:** `big(10)^400` passes a
  finiteness check and is stored as `Inf`; a positive `1e-46` is stored as `0f0` in `Float32` and
  selects the case of exactly 0 in silence. Convert first, check the converted value, and refuse a
  positive input that rounds to 0 where 0 selects another method (M1 round 1b, the same plan)
- **a relative measure whose scale is a total of the input:** with every velocity zero, the scales
  `Σ m|w||v|` and the kinetic energy are zero and the measure is `Inf`. State the domain where the
  scales are positive in the statement (I round 1a, the same plan)
- **a test that pins the class of a dense solve on a matrix that is singular in exact arithmetic:**
  where lattice columns sit on grid nodes, a constraint matrix loses rank (24 of 32) and its Schur
  matrix has a smallest LU pivot near `1e-18`. Whether that pivot rounds to zero, so that `\`
  throws `SingularException`, depends on the CPU and the BLAS kernel: macOS and some x86 runners
  passed, other x86 runners threw, on the same head. A local pass is no evidence. Compute the rank
  of the input in the test, accept both classes on a rank-deficient case with the exception named,
  pin the class only on a full-rank case, and read every CI runner before the critic (L1, found in
  CI after verify 2, the same plan)
- **a text check that counts a name with a fixed-string match:** `grep -cF 'function plan'` also
  counts `function plans`, so a new name that extends a counted one fails the check while the
  counted function is still defined once. Count a name with a word boundary, and run each count
  check on the head after every rename (L1 verify 3, the same plan)
- **a computed property stated without the problem class that its derivation assumes:** the order
  conditions of a Runge–Kutta tableau read the row sums `A𝟙`, not the stored nodes `c`, so the
  computed classical order is the order on an autonomous problem; a page stated it unqualified,
  and where `c ≠ A𝟙` the order on `y' = f(t, y)` can be lower. In the same way, a docstring said
  that the amplification matrix of a pair depends on the step `ν` alone, which holds only in the
  scaled variables `(ωq, p)`. Name the problem class, the variables and the endpoints of an
  interval in each sentence that states a computed property, and check each against the code
  path that computes it (G, a review after verify 3, and F, after the merge, *a Runge–Kutta
  diagnostics plan*)
- **a cell formatter that writes a high-precision infinite value through a `printf` format:** an
  error constant of `BigFloat` `Inf` went through `%.4g`, while the decided format writes "∞". The
  tests built the cells through the generated pages, which hold no infinite value, so every test
  passed. Convert once to the display type, test `isinf` on the result, and call the formatter
  directly with an infinite and a zero value (G, the finish after verify 2, the same plan)
- **a precision test that compares a function with itself at a higher precision:** a step that
  rounds through a fixed precision, such as `Float64.(x)` inside a `BigFloat` routine, gives the
  same values at 256 and at 512 bits, so the comparison cannot fail on it. The mutant survived that
  test, and an `≈` against `Float64` closed forms, with the default `rtol` of about `1.5e-8`, did
  not see it either. Compare with an exact reference at the working precision, such as a closed
  form, within a bound near its `eps` (T round 1b, the same plan)
- **a test of a clamp or a guard that starts where the clamped and the unclamped paths agree:** a
  Newton wrapper clamped a negative iteration cap to 0, and its test started at the root, where 0
  steps and 1 step return the same iterate. A mutant that clamps to one step survived the whole
  testset. Start such a test where one step changes the result, off the root, and keep the case at
  the root beside it (NI1 verify 2, *Port the solver consumers to the solver package*)
- **a measurement column that reads a field the code under test never fills:** a script printed the
  maximum multiplier of a projection from the solution's `λ`, which the projection never writes,
  so the column read zero for every method, and the report built a finding on it. Before a column
  goes into a table, run it on a case where the value is known to be nonzero, such as a method
  that the projection must correct, and read the value from where the solver keeps it (R3 round
  1, *a Runge–Kutta diagnostics plan*)
- **a source change whose old meaning a docs test asserts:** a branch changed what `rtol` of a
  stability decision means, and a fixture in `docs/test/` that a page generator calls still
  asserted the old meaning. The suite stayed green, the critic passed the head, and only CI's
  Documenter run failed. Where the diff changes a function that a docs generator or a test under
  `docs/` calls, check the pull request's Documentation workflow, its tests included, and count a
  PASS without that run as an open gate (R4 verify 2, *a Runge–Kutta diagnostics plan*)
- **a wrapper that widens coordinate or derivative-order arguments and forwards them unchanged:** an
  evaluator on `(x::Real, y::Real)` or `d::NTuple{2, Integer}` throws `MethodError` on `(0, 0.5f0)`
  or `(Int32(1), Int32(0))` when the inner routine needs one coordinate type or `Int` orders. Call
  `promote(x, y)` and `Int.(d)` before the inner call. Test mixed coordinates and `Int32` order
  tuples (PS1 round 1, *a spline-MHD plan*)
- **a relative constraint or gauge check on a zero-mean-projected field:** after a projection
  subtracts a nonzero constant `P0`, the field holds only `O(eps(T))` cancellation noise. The ratio
  `abs(dot(iota, p)) / (norm(iota) * norm(p))` then reaches `O(1)`, while a nonzero field or
  `P0 = 0` passes. Floor the denominator with the pre-projection or unit-state scale. Test a
  projected nonzero constant and a pure-pressure state (M7 round 1 and verify 2, the same plan)
- **an affine coordinate-map test on a square shifted domain or a one-coordinate component:** a
  square domain (`Lx == Ly`) or a component `B(x)` independent of `y` hides axis-scale swaps
  (`sx`, `sy`) and duplicate-axis scales (`sy = sx`). Test on a shifted domain with `Lx != Ly`.
  Evaluate a component that depends on each coordinate separately (M8 round 1b, verify 2 and verify
  3, the same plan)
- **a sparse SPD operator assembled in `Float32` before a cast to `Float64` for CHOLMOD:** the sum
  `M + c^2 * C' * M2 * C` in `Float32` rounds away `M` at large `c`, so the cast matrix loses
  positive definiteness or rank in silence. Promote the sparse factors to `Float64` before the sum.
  Check `issuccess` on `cholesky(Symmetric(S); check = false)`. Test large `c` in `Float32` (M8
  round 1, the same plan)
- **a widening helper that promotes an integer input with `float(V)` for a `BigFloat` output:**
  `float(Int64)` returns `Float64`, so an `Int64` vector paired with a `Vector{BigFloat}` output
  passes a precision guard (`256 >= 63`) while intermediate scratch runs in `Float64`. Promote with
  `promote_type(T, eltype(out), float(V))`. Test an `Int64` input into a `BigFloat` output against
  exact `BigFloat` arithmetic (M9a verify 2, the same plan)
- **an unconstrained consistent `L²` B-spline projection of sharp positive features:** on a coarse
  or high-degree mesh, Gibbs undershoot drives the projected spline negative even where the target
  is positive everywhere. A width clamp hides the sample distribution and still fails on coarser
  meshes or higher degrees. Split the target into a consistent `L²` background and a non-negative
  lumped-mass `L²` excess, with a total-lumped fallback for negative excess. Test positivity across
  coarse meshes and spline degrees (M9c round 1, the same plan)
- **an outcome class outside the decided set, with no record:** a benchmark's *Done when* listed
  the outcome classes that its sweep may give, and the sweep gave 84 `DomainError` cases, a
  `cos(Inf)` in an extrapolation. No `KNOWN_ISSUES.md` entry named the class, and neither the
  builder nor the critic saw it; the dispatcher found it. The builder counts every outcome class of
  the run, compares the counts with the decided set, and records each class outside the set before
  round 1 (NI2d, *Port the solver consumers to the solver package*)
- **a measurement that reads a solver's iterate or parameters after a driver returns:** a driver
  such as `integrate` advances the solver's state past the step that the measurement means, so the
  read sees another state. The residual read there was 5.40 against a final `fnorm` of 7.06e-15,
  and the Jacobian rank was that of another system, 12 of 13 in place of 5 of 13. Record the
  quantity inside the solve, through a callback, such as a `jacobian` callback that keeps the last
  Jacobian, and check that the recorded residual equals the solver's reported `fnorm` (NI2c,
  *Port the solver consumers to the solver package*)
- **a squared scale or inverse temperature (`T^2`, `inv(T)^2`) inside a mobility matrix and its
  paired affinity:** forming `T^2` and `inv(T)^2` separately overflows for `T > sqrt(floatmax)`
  or `T < inv(sqrt(floatmax))` into `0 * Inf = NaN` even on a uniform equilibrium. Cancel one
  power of `T` analytically between the mobility and the affinity, and test uniform states below
  `inv(sqrt(floatmax))` and above `sqrt(floatmax)` in `Float32` and `Float64` (MT2 round 1,
  *a metriplectic MHD plan*)
- **a `(mantissa, exponent)` dual or hyperdual routine that converts an intermediate back to a
  plain float:** reverting to a plain float inside `hypot`, `/`, `inv` or `^` re-introduces
  subnormal underflow and overflow on opposite-exponent inputs, and an unguarded `0 * Inf` or
  `0 * NaN` tangent poisons every derivative. Keep `(m, e)` form through every normalisation step,
  guard zero tangents, and test opposite-exponent `Float32` and `Float64` states (MT3 rounds 2
  and 3, the same plan)
- **a scaled product `a * b / scale` rescaled by dividing one factor or the larger factor:**
  dividing a single factor underflows when `scale >> 1`, and dividing the larger factor overflows
  when `scale < 1`. Split `scale` across both factors with exponent-balanced `ldexp` shifts, and
  test both `scale >> 1` and `scale < 1` in `Float32` and `Float64` (MT4 round 4, the same plan)
- **a pre-commit finiteness guard that checks operands rather than the committed value:** checking
  `all(isfinite, x)` and `all(isfinite, dx)` misses `x + dx` overflowing to `Inf` when `x` sits
  near `floatmax(T)`, writing `Inf` into caller buffers and returning `SUCCESS`. Validate the
  computed committed array before mutating caller output buffers, and test `x` near `floatmax(T)`
  with disjoint and aliased buffers (MT4 finish, verifier, the same plan)
- **congruent diagonal density scaling `D ∝ (n / n_max)^(-1/2)` inside matrix-free PCG under high
  contrast:** under contrast `C = n_max / n_min`, `D` spans `[1, C^(1/2)]`, so quadratic inner
  products `p' * A * p ~ D^4 ~ C^2` overflow `floatmax(T)` above `C ~ sqrt(floatmax(T))`. Centre
  `D` around `1` by a power-of-two shift, and test contrasts above `sqrt(floatmax(T))` in `Float32`
  and `Float64` (MT5 round 2, the same plan)
- **a multi-term inner-product invariant check scaled by one shared `(sA, sB)` across all pairs:**
  when field pairs differ by large exponents, one shared scale flushes the smaller pair into
  subnormals or zero and turns a corrupted residual into a silent `(true, 0.0)` pass. Scale each
  inner-product pair independently by its own power-of-two exponent before combining at the maximum
  exponent, and test opposite-scale states with one corrupted component (MT6 rounds 3 and 4, the
  same plan)
- **a power-of-two rescaling `ldexp(x, k)` of an input that may carry a dual-number tangent:**
  `ldexp` scales the primal and every partial by `2^k`, so a rescaled primal of order `1` still
  overflows the intermediate dual products near `floatmin(T)` and on subnormals. Extract the plain
  primal (in pure `Base` where `ForwardDiff` is not a dependency), rescale and evaluate on plain
  floats, and propagate the first-order tangent analytically through the unscaled derivatives. Test
  `ForwardDiff` at `(3.0e-308, 1.0e-306)` and `(2.0f-38, 1.0f-36)` and on subnormals (MT1 verify 2,
  the same plan)
- **a no-mutation test that snapshots an uninitialised output buffer:** `similar(u)` can hold `NaN`
  bit patterns from recycled memory on another runner, so `out == out_snap` compares `NaN == NaN`
  and fails intermittently, in CI only. Fill the buffer with a finite nonzero sentinel before the
  snapshot (MT1 verify 2, the same plan)
- **the error path of the second of two symmetric substeps:** a Strang step with two half kicks
  has an overflow check, a label and a rollback in each, and the tests drove only the first to
  overflow. A critic passed the branch; the gate's named mutant that changed the second kick's
  label survived. Drive every substep that carries its own guard to its failure, and assert its
  label and the bit-exact rollback (E3 verify 2, *the coadjoint-orbit extension of a Vlasov
  solver package*)
- **a conservation bound whose drift grows linearly with the step count:** about `8.5 eps` per
  step, so a bound of a fixed multiple of `eps` holds up to a run length and fails past it. State
  the step count in the clause, scale the bound with it (`c · n · eps(T)`), and add a run long
  enough to show the growth (E3, advisor Q5, the same plan)
- **an invariant on the branch that truncates or caps the state:** a step that drops the rank of a
  start above `rmax` must still keep the mass, and every test started below the cap, so the branch
  ran in no test. Start one test above each cap and assert every invariant there (E4 verify 2, the
  same plan)
- **an invariance test on a state cut to a rank between two nearly equal weights:** the kept
  subspace depends on rounding there, so two states that agree in exact arithmetic differ by far
  more than `eps`. The cut at rank 6 lay between weights that differ by 0.9 % of the largest. Once a
  dense factor replaced the separable one, the test passed on the local machine and failed on some
  x86 runners. Compare the uncut states, with a bound from the backward error of the factorisation,
  or cut at a measured gap (M5b round 2, *Develop bracket-based Vlasov methods for small
  computers*)
- **an invariant bounded by a multiple of `eps(T)` after steps of an iterative implicit solve:** a
  solve that stops at a residual relative to `‖b‖` has a relative forward error of up to `‖A⁻¹‖`
  times that residual times `‖b‖ / ‖x‖`, and this ratio grew from 260 at step 10 to 1.0e4 at
  step 15. One passing run does not prove the bound: a run at 124 `eps` met the bound of 839 `eps`,
  and one-ulp changes of its start broke it in 13 of 600 draws on the base. Measure the ratio over
  the run, assert where it leaves a margin, and repeat the check over one-ulp draws before the
  critic (M5b round 2, the same plan)
- **one round-off bound for several components, taken from the largest of them, that selects a
  shortcut:** a uniform component of 1e15 made a component that varies by 1 pass as uniform, the
  constructor took the path of a constant potential, and the energy came out at 0.58 in place of
  0.37. No critic of three rounds tested it, and the dispatcher dismissed the review comment because
  no mesh resolves such a shift; a flat profile along the large component needs no resolution. Give
  each component its own bound, and test a large uniform component beside a varying one of order 1
  (M5b, review of the pull request, the same plan)
- **a branch-free formula that selects with a multiplicative factor at a point a model produces
  exactly:** `sign(x)`, `flipsign` or `min` at `x = 0` has a zero derivative there, so the curvature
  is lost. A logistic factor selected by `sign(x)` gave a second derivative of SiLU at `0` of `0`
  in place of `1/2`, symbolically at `+0` and through nested `ForwardDiff` at `-0.0`, and every
  selector tried failed at one signed zero. Put `abs` only inside an exponent, and test the second
  derivative at `+0` and `-0.0` and a Hessian of `σ(w x + b)` at `x = 0` with `w < 0` (ANN1
  verify 2, *a variational PDE integrator plan*)
- **an intermediate that overflows on the way to a finite result, under automatic
  differentiation:** the value survives (`x / (1 + Inf) = 0`, `y - abs(y) = -Inf` inside an
  exponent), but a dual partial forms `Inf / Inf` or `0 · (-Inf)` from a constant carried with zero
  partials, so the derivative is `NaN` where the true one is about `0`. Form each intermediate so
  that it overflows only where the result does (`y / 2 - abs(y) / 2`), and test the first
  derivative at `-floatmax(T)` and just beyond each overflow threshold in each precision (ANN1
  rounds 1a, 1b and verify 3, the same plan)
- **a relative accuracy bound stated "wherever the reference is normal":** gradual underflow loses
  relative accuracy already where an intermediate such as `e^{βx}` is subnormal while the result
  is still normal, a band of `5` to `7` in `βx` below `log(floatmin(T))`, with up to `46` ulp in
  `Float32` and `291` in `Float64`. State the bound on the intermediate's normal range, and the
  mixed bound `eps · max(|ref|, 1)` everywhere (ANN1 round 1a, the same plan)
- **a continued run held to the tolerance of a single run:** a run split at step `n` and
  continued differs from one run over all steps by a few ulp at the restart, and a step that
  feeds its own round-off forward, such as a projection that carries its last correction,
  doubles that difference at each step (`29.5 eps` measured against a bound of `8 eps`).
  Derive the bound from the growth per step, such as `8 · 2^(n_steps - n) · eps`, and check that the defect
  the test guards against still lies far outside it (build round 2 of the integrator package's
  projection reset, *Redesign the solver interface of the integrators' base package and the
  integrator package*)
- **a test or benchmark fixture whose initial field places a grid velocity on a periodic wrapping
  discontinuity:** when simultaneous zero field and zero forcing hold a Nyquist velocity at the
  Brillouin zone boundary `-Vmax`, a 1-ulp round-off sign flip across Julia versions or platforms
  wraps the velocity to `+Vmax`, flipping the sign of a linear moment (such as the `k = 0`
  current) and turning a time-reversibility or base-vs-head check into an `O(1)` jump while
  quadratic energies stay unchanged. Shift the initial field off the boundary with a
  divergence-free offset and guard the fixture with a `±eps(T)` perturbation before reversal
  (E round 1 CI, *a Vlasov-package audit plan*)
- **a hand-rolled norm replaced by `LinearAlgebra.norm` in `Float16` or near the square root of
  `floatmin(T)`, or widened through `Iterators.map` on an empty view:** on Julia 1.13,
  `LinearAlgebra.generic_norm2` squares `Float16` entries and narrow subnormal-square ranges
  (`1e-23..1e-20` in `Float32`, `1e-161..1e-155` in `Float64`) before widening, losing relative
  accuracy, while `LinearAlgebra.norm(Iterators.map(Float32, @view x[1:0]))` throws `MethodError`
  because the generator has `eltype === Any`. Widen `Float16` inputs with a typed fallback or guard
  empty views, and test both empty views and subnormal-square magnitudes in every precision the part
  claims (S11 and S12 round 1, an MHD package's audit plan)
- **a positivity guard `x > zero(R)` assumed to reject zero-primal `ForwardDiff.Dual` inputs:**
  under `ForwardDiff` 1.5, `<` compares `(value, partials)` lexicographically, so
  `ForwardDiff.Dual(zero(T), one(T)) > zero(Dual)` evaluates to `true` and reaches `exponent` or
  `log` with a zero primal, throwing `DomainError`. Check the primal value (`ForwardDiff.value` or
  `floor`/`ceil` in pure `Base`) and probe every positivity guard with `ForwardDiff.Dual(zero(T),
  one(T))` in `Float64` and `Float32` (S11 round 1a, an MHD package's audit plan)
- **a `ForwardDiff.Dual` tag written as a bare type literal, or a setup probe that checks
  `x isa Real && !(x isa Bool)` on dual returns:** an unregistered bare tag type fails with
  `DualMismatchError` when a user callback calls `ForwardDiff.derivative` inside the dual
  evaluation, while `ForwardDiff.Dual{Nothing, Bool, 1}` and a foreign-tag `Dual` satisfy
  `Real && !(x isa Bool)` and fail only at runtime. Register every internal tag with
  `ForwardDiff.Tag(f, V)`, test nested `ForwardDiff.derivative` callbacks, and probe setup guards
  with `Dual(true, false)` and a foreign-tag `Dual` (S13 pre-critic and round 1, an MHD package's
  audit plan)
- **an overflow or underflow guard removed as unreachable from a uniform-mesh bound:** a
  quadrature-node guard such as `1 / R^3` that cannot overflow on a uniform mesh triggers on a
  strongly graded non-uniform mesh whose first cell sits near `1e-103` (`Float64`) or `1f-13`
  (`Float32`) while the domain endpoint stays `O(1)`. Probe every mesh-geometry guard on a graded
  non-uniform mesh before removing it, and keep a graded-mesh test beside uniform-mesh cases (S12
  rounds 1a and 1b, an MHD package's audit plan)
- **a quantity held in a converted form and converted back, in place of a fresh evaluation:** a step
  reused the held gradient for the slope of a line search. The gradient was held as a lift, and the
  way back to the tangent vector amplified round-off, where the spec said that both slopes carry the
  same error. Against a `BigFloat` pairing, the held slope had a median relative error of `3.5e-4`
  and the evaluated one `7.6e-6`, in `Float32`, for one method on ill-conditioned points, while the
  test at well-conditioned points agreed to `100 eps`. Measure both forms against a higher precision
  on ill-conditioned inputs before the spec calls the difference round-off, and decide the accepted
  loss there (B, before round 1, the optimiser package)
- **a record of evaluated points keyed by the step length along the present direction, and cleared
  when the direction changes:** where the new direction is a multiple of the old one, the same
  points come again under other step lengths, and up to three were evaluated twice. Decide in the
  spec whether "no repeated evaluation" means per step length or per point, and probe a direction
  that is shortened after a non-finite value and then rejected (B round 1b, the optimiser package)

## A type or an interface

- an argument of another integer type, such as `Int32`, where the code widened `Int`
- **a view that shares a mutable cache with the object it wraps, run more than once:** a
  single-run test cannot see state that a step reads from the previous step and that no run
  resets. A second run or a second view starts from the first run's last state. An ensemble's
  member views of a projection integrator shared its cache, and two of the projections read the
  last step's multiplier at the first step of the next member, which then ended `Success` off its
  own run by 7.6 %. Run the same object twice, run two identical members, and compare each result
  with a fresh run (round 1, *the member view of the integrator package's projection integrator*)
- **a call that clears state and then validates a later argument:** a run that resets the caches
  it carries from the previous step, and only then builds a step whose constructor rejects a
  forwarded keyword, throws with the state lost. A caller that catches the error and continues
  the earlier run then starts from cleared state. Put every check and every constructor that can
  throw before the first write, and test a refused call followed by a continuation against one
  uninterrupted run (review after the critic's PASS, *the run-start reset of the integrators'
  base package*)
- a concrete storage type passed through `Type{<:X{T}}`, which a method may ignore
- **a keyword that a method forwards to a sub-call whose result it returns as a field:** a test
  that reads the field only at the keyword's default cannot see the keyword dropped. A pair's
  `computed_order` returned each tableau's own result as `q` and `p`, and both mutants that left
  `rtol` out of those calls survived, because every test of `q` and `p` used the default `rtol`.
  Read the forwarded fields at a non-default value that changes them (B round 1a, *the order
  diagnostics of a tableau package*)
- **a guarantee stated for a method that another package's entry point wraps:** a method of a
  generic of the base package refused a second save into a group that held a list, and the
  changelog stated the refusal for the file-path form too. That form, in the base package's
  extension, opens the file with the default `mode = "w"`, which truncates it, so the method
  never sees the first list and the refusal never runs. No test or critic of the part called the
  wrapping entry point with its defaults; a review of the pull request found it. Call every
  entry point that forwards to the method with its own defaults, and state each guarantee only
  for the forms where it holds (PM1, after verify 2, *the particle package*)
- **an occupied check that tests only some of what the writer creates:** a check that refuses a
  target before any write looks for the objects of a layout, while the writer also creates a
  marker of another kind, such as an attribute, a lock file or a key. A target that holds only the
  marker passes the check, and the writer fails at the marker after everything else is written.
  A trajectory's constructor checked a group for its six datasets and groups, then wrote the
  attribute `nstored` last; a group that held only that attribute was left with every object and a
  stray counter. Check for every name the writer creates, of every kind, and test a target that
  holds only the marker (PM3 round 1b, *the particle package*)
- every structured leaf of a container, such as a skew-symmetric or a triangular leaf beside the
  symmetric one
- **a validity check written against an interface wider than the arithmetic that uses the
  value:** `applicable(length, x)` accepts the string `"ab"` as two values, and `x isa Number`
  accepts a complex value; the first runs with `convert(Float64, 'a') == 97.0` and no error, the
  second throws `InexactError` at the conversion to the real element type wherever the imaginary
  part is not zero. Check what the arithmetic needs (`Real` entries), and test a string, a complex
  scalar and a complex vector (I2 verify 2 and the finish after verify 3, *Revive the
  multisymplectic package*)
- a device array under `allowscalar(false)`
- a device claim read from a `JLArray` run, for a method that factors a small block with `lu!` and
  `ldiv!`: a `JLArray` raises "Scalar indexing is disallowed" there, because JLArrays has no `lu` and
  `inv` fails the same way, while Metal supplies an `lu!` and runs the method. A `JLArray` failure
  shows no device limit and a `JLArray` pass shows no device support, so a `KNOWN_ISSUES.md` entry
  that says "host only" can be false on Metal. Measure the claim on Metal through Kaimon, against a
  dense host reference and not a host twin of the same code, and put the Metal row in
  `test/devices/metal.jl` (A round 1 and the pull-request review, *Implement multi-modal symplectic
  autoencoders*)
- the precision of a device: Metal has `Float32` only, and a `Float64` array or scalar raises an
  error. Query `KernelAbstractions.supports_float64(backend)`; do not hardcode a default. Metal has
  no `qr` and no `svd` on an `MtlArray` (the solver package's capability spike)
- **an option, off by default, stored as a `Bool` field of a struct that a device kernel takes:**
  the kernel then holds the code of the option also where it is off. In the solver package a large
  `ComplexF32` kernel stopped compiling with the default options, with an internal error of
  Apple's compiler in 4 of 4 runs, where the base compiled in 7 of 7. No host test can see this.
  Carry the option as a type parameter, and run the existing device tests on a real device before
  the critic, not only the new one (C before round 1, *Redesign the optimiser package*)
- a mutable static array offered as an iterate: `x + α * d` and `map` on an `MVector` or an
  `MMatrix` return a new mutable array, which the heap holds, so no method makes it `isbits` or
  allocation-free while the type stays (L-a round 1, *Design the solver package*). A plan that lists
  `MMatrix` among the iterates of a zero-allocation clause is naming the in-kernel storage that a
  storage spike decided; the clause belongs on the immutable form (`SVector`) alone, and a mutable
  static array that is an iterate for the call form carries no allocation promise.
- a non-`isbits` element type, such as `BigFloat`, on a path that builds an `MMatrix`: StaticArrays
  refuses `setindex!` on it, so an R1 kernel written for `Float32` and `Float64` has no `BigFloat`
  method (I round 1a, *Design the solver package*)
- the backend of a result, not only that it runs: `zero(Y)` of a device point (G5, *Simplify GO and
  GML for 0.9*)
- a deleted method of a dependency's function, whose generic fallback then answers with another
  shape, here or in the dependency's own methods (G5, `alloc_h`)
- a default accessor on a supertype that one of the package's own subtypes cannot answer (G5,
  `gradient(::BFGSState)`)
- a cotangent of the leaf's own structured type, and one of another precision, where the hook asks
  for a leaf of the same type (G7, K17 and K20)
- a pullback seeded with the other float type — `back(one(value))` with a `Float64` seed on a
  `Float32` network: one pullback hands back the seed's type at every leaf and the other converts it,
  so the two disagree where the data does not. Decide the seed's conversion per pullback and test
  each precision with a seed of the other type (M1b round 1a, *Simplify the optimiser package and
  the learning package for 0.9*)
- a device row checked only against a host twin that runs the same code, so wrong arithmetic passes
  both; and an equality over several storage blocks tested only by changing every block at once
  (G7, verify 2)
- a new call in a constructor path that allocates nothing itself but stops the caller from
  inlining, so construction allocates more (G7, K19)
- a module loaded by path as a plug-in: one that loads but lacks a required member gives a
  traceback, and one that calls `sys.exit` at import exits with its own code; check the members
  after the load and catch `SystemExit` (N2 round 1, *Unify the agent configuration*)
- a plug-in member that the loader checks for presence only, where the spec fixes its type, such
  as "one string": a list or `None` loads and prints its repr (I round 1, *Unify the agent
  configuration*)
- a stencil width whose length `(2w+1)^D` overflows `Int`: `w = typemax(Int)` on a 1×1 grid
  reported length 1 (how to write it: `defensive-julia.md` D33) (P10, *Rewrite the reduced basis
  packages*)
- an index form that the signature admits and the parent refuses: a single
  `Vararg{Union{CartesianIndex, Tuple, Integer}, N}` `getindex` accepts mixed forms, which the
  `AbstractArray` fallback then rejects with its own `ArgumentError`. Uniform forms per method would
  add the ambiguities the part forbids, so decide the mixed case explicitly (P10, *Rewrite the
  reduced basis packages*)
- a function argument that a method only passes on: a method whose parameter is typed
  `rhs::Base.Callable` is not specialised on the function it is given, so its runtime dispatch costs
  bytes that an exact `@allocated` comparison against the caller's typed path sees — 16 to 800 B per
  call — and those bytes depend on what the process ran before. Type the parameter as
  `rhs::F) where {F <: Base.Callable}`; the ast-grep rule `unspecialised-callable` finds such a
  parameter (P41, *Rewrite the reduced basis packages*)
- a copy removed by preallocating the result with `similar(operand, …)`: it pins the element type of
  that operand, so a mixed input loses the type the product would have promoted — a Float32 basis with
  finite Float64 coordinates returned `±Inf Float32` instead of a finite Float64 result (how to
  write it: `defensive-julia.md` D2) (P29, *Rewrite the reduced basis packages*)
- the scalar-indexing state restored by copying one value into both stores: `allowscalar` writes a
  task-local key and a process-wide default, and `@allowscalar` restores only the task-local key,
  so a test that captures the task-local value alone leaves the default changed for every later
  file in the process. Capture both, write neither, and assert both after the scope (M5,
  *Simplify the optimiser package and the learning package for 0.9*)
- a host array mixed into a device broadcast: a `JLArray` broadcast reads a host `Matrix`, so a
  test that compares values on the device cannot see one, and a mutant that allocates the encoding
  on `CPU()` survives. Assert the backend of what the layer produces (M5, *Simplify the optimiser
  package and the learning package for 0.9*)
- a parameter set read by position instead of by name: a forward pass that takes the head products
  by their position in a `NamedTuple` gives a different result for the same values in another
  order, where the parent read them by name. Read the fields by their names, and test a parameter
  set whose fields are reordered (M5, the learning package)
- a definition between a docstring and its definition, such as a `@noinline` throw helper: it
  takes the docstring, which then documents the helper, and every `@ref` to the name turns into
  an unresolved reference, so `makedocs` fails. Put the helper above the docstring, and run the
  reference check even for a change that reads as prose only, with no `@ref` (M5, the learning
  package; A5, *Rewrite the reduced basis packages*)
- a rename of a field that one type carries and another keeps: an item names one architecture, and
  a second type of the same family keeps the old field name, so the family is now named two ways.
  Grep the family for the old name, and record the one the item does not name (M5, the learning
  package)
- a batch applied by indexing one sample per step inside a Zygote-differentiated path: the adjoint
  of each `getindex` allocates a cotangent of the whole batch, so one step allocates O(k²) in the
  batch size, and a test at one size cannot see it. Map over `eachcol` of the batch, keep the input
  gradient (no `ignore_derivatives` on the input), and add an allocation-difference test across two
  batch sizes (B2a, the learning package)
- a cost premise that times the build of a generated function and never calls it: the run-time
  compilation of the first call is two orders larger than the build, and it lands in the test file
  and in the CI job's `timeout-minutes` instead of in the premise. Time the first call once per
  width, and write the growth into the premise and into the clause that rests on it (P39, *Rewrite
  the reduced basis packages*: 7.2 s to build at `m = 10` against 762 s for the first gradient
  call, so the check that times the build saw neither)
- **an allocation reading taken through an entry point that rebuilds its state every call:** each
  call allocates about 32 MB in a few discrete buckets, so a single reading of the per-epoch cost
  moves by a whole bucket, and the difference of two lengths cannot be trusted once. Test the
  public entry and not only the inner function — a reading of the inner one passes while the public
  one is free to stop calling it — take the minimum of ten calls at each of two lengths, and then
  the lesser of two consecutive readings: on the floor one reading failed 1 of 60 and 1 of 240,
  while the lesser of two failed 0 of 120 (P39, verify 2 and the two advisor rulings,
  *Rewrite the reduced basis packages*)
- a lookup by name through a view that leaves a field out: `harness get develop` read the
  profile's render values, which omit `develop`, and refused a profile that sets it with "the
  profile has no key 'develop'". Give each reader of a field the view that holds it, and test the
  lookup of every field of the type (B3 critic, *Make the Harness enforce strict Python*)
- a constructor that stores the caller's mutable argument while a compiled trace freezes its
  values: a later mutation makes the forward pass and the compiled derivatives disagree. Copy the
  argument at construction, and test a mutation after the compile (B round 1, *Extend the Lagrangian
  network package with the methods of the literature*)
- an untyped keyword that a length guard reads and a typed field rejects: a scalar or a tuple passes
  the guard and fails in `new` with a `TypeError` that names a type parameter, not the argument.
  Type the keyword, and match the message, because the unfixed code throws a `TypeError` too (B
  round 1, same task)
- **a size guard shared behind methods that dispatch on the shapes of both arguments:** a vector
  beside a matrix misses every method and throws `MethodError`, where the clause promises the guard's
  `DimensionMismatch`, and the pair that the tests try still passes. Dispatch on one argument and
  leave the other `AbstractArray`, so the guard runs first, then test every mixed pair of shapes
  (D verify 3, *Extend the Lagrangian network package with the methods of the literature*)
- **a guard that checks the values of an array argument and not its shape:** an `n × 1`, a `1 × m`
  or a vector argument, or a scalar, broadcasts against the `n × m` matrix it is compared with,
  passes the value guard, and throws a `BoundsError` further in; an `n × m × 1` array runs. Check
  `size(x) == (n, m)` at the entry, before the value guard, and test each shape that broadcasts
  (M1 round 1b, *a rework of particle-remapping examples*)
- **an index guard written as `i isa Integer && i ≥ 1`:** a `Bool` is an `Integer`, so `true`
  passes and reads as index 1. Decide whether a `Bool` index is refused, and test `true` beside the
  out-of-range and non-integer cases (ANN2 verify 2, *a transfer of nonlinear variational
  integrators*)
- **a guard on the entries of a collection of index pairs that checks each entry's values and not
  the collection's type or each entry's length:** a one-element pair `[(1,)]` throws a
  `BoundsError`, and a tuple of pairs `((1, 2),)`, a vector of vectors `[[1, 2]]` or a triple
  `[(1, 2, 3)]` throws a `MethodError`, where the clause promises an `ArgumentError`. Check the
  container type and `length(p) == 2` before the value guard, and test each malformed shape (ANN2
  verify 2, same task)
- an order of entries that the tests check only inside one item: a contract check that lists its
  violations property by property, with a `:shadowed` entry before the entry of the same
  property's call, passed every test with each `:shadowed` entry moved to the front of the list.
  Test a fixture whose entries span several items and kinds, such as a throw in an earlier property
  and a shadow in a later one (J6a round 1, *Strengthen the Julia coding layer of the harness*)
- a test fixture that defines a function or a type in `Main`: the test files of a group share one
  process, so the binding stays for every later file and can change what a later check reads. Run
  a check that needs a definition in `Main` in a fresh process (`Base.julia_cmd()` with the active
  project), and keep the other fixtures in the test file's own module (J6a round 1, same task)
- a report that names the place where a fact is seen, not where it comes from: a check that walks
  a submodule and its parents named the module that held the binding, so a submodule with `using
  ..Parent: name` read as the module that defines its own `name`. Name the owner
  (`parentmodule(f)` of the bound function), and test a binding that a module imports from its
  parent (J6a round 1, same task)
- **a comprehension or a closure that captures a variable the enclosing loop reassigns:** the
  variable becomes a `Core.Box`, and every operation on it infers `Any`, while the return type can
  still infer, such as `Bool`, so an `@inferred` test passes. Two such sites of the first design
  passed the critics, and the branch verifier found each after a PASS, at the cost of an
  arbitrator ruling and a fix round each. Write the step as a broadcast or a library call, such as
  `LinearAlgebra.diag`, and add a testset that scans the lowered code of every method of the file,
  `!occursin("Core.Box", string(Base.uncompressed_ir(m)))`, with an anti-vacuity assert on the
  count of methods and on named methods; it runs on Julia 1.12 and 1.13 (C verify 2 and verify 3,
  *a stability-diagnostics plan*)
- a positional argument of a Makie recipe that the caller replaces after the plot is made: Makie
  0.24 stores each argument with its concrete type, so `p[1][] = x` with a value of another
  concrete type, such as a tableau of another stage count, throws a `MethodError` from
  `ComputePipeline` (``Cannot `convert` an object of type``), while a value of the same type
  recomputes. Decide the edge in the spec (a documented limit or a looser argument type), and test
  both a same-type and an other-type replacement (E round 1, both critics, *a stability-diagnostics
  plan*)
- **an element type predicted for an element type `T` that is not concrete:** `typeof(one(T) / 1)`
  throws a `MethodError` for `T = Any`, and storage of type `Matrix{T}` for an abstract integer `T`
  throws an `InexactError` on `Integer[0, 1]`, where the solve gives `0.5`. The base's `vcat` splat
  promoted both inputs to `Matrix{Float64}`. Each fix that guessed the type for one abstract `T`
  failed on the next one. Type the result only where `isconcretetype(T)`, keep the base path for
  every other `T`, and test `Any`, `Real` and `Integer` input, empty and not empty (T round 1a,
  verify 2 and the arbitrator's redesign, *a Runge–Kutta diagnostics plan*)
- **an inference query whose signature is wider than the argument type of a call:** from Julia
  1.14, the argument type of `Float64` in a call `f(Float64, s)` is `Core.TypeEgal{Float64}`, a
  strict subtype of `Type{Float64}`. `Base.return_types(f, (Type{T}, Int))` gave `Any` where a
  dependency's body lost the type, while `@inferred f(T, s)` passed, and only the 1.14 and nightly
  jobs of CI failed. Query with `(Core.Typeof(T), Int)`, and run a type assertion on the
  pre-release Julia too (T after verify 3, *a Runge–Kutta diagnostics plan*)
- **a dependency's constructor that builds a type parameter from a runtime value:** the solver
  package's `LevenbergMarquardt(T; μ₀)` ends in `Val(scaling)`, and its block-elimination problem
  carries a `Bool` type parameter, so a consumer's setup function that passes a caller's `μ₀`
  infers `LevenbergMarquardt{T, Val{_A}}`, and the solve's return infers `Any`, though every value
  is right and the base inferred concretely. Both critics passed it; the branch verifier found it
  after the PASS, at the cost of an arbitrator ruling. Run `Base.return_types` of each new entry
  point with the runtime arguments passed through a closure, before the critic, and route a loss
  that the dependency causes to its known issues with the measured cost (MSI1 after verify 3, *Port
  the solver consumers to the solver package*)
- a keyword guard written `x == DEFAULT || throw(ArgumentError(…))` on an untyped keyword: for
  `x = missing`, `==` returns `missing`, and `||` raises `TypeError: non-boolean (Missing) used in
  boolean context` in place of the guard's `ArgumentError`. Compare with `isequal`, and test
  `missing` and `nothing` beside the default and one other value (G round 1, both critics, *Port the
  solver consumers to the solver package*; the integrators' base package)
- **a garbage collection inside the measured step of an `@allocated` bound:** the bound passed
  locally and in every critic round, and failed in CI only, 2480 against 2048 B, because a
  collection fell inside the measured call. Measure with `GC.enable(false)` around the warm call,
  restored in a `finally`, and keep the bound (E1 after verify 3, *the coadjoint-orbit extension of
  a Vlasov solver package*)
- **an allocation ratio against a fresh-buffer step after moving an allocation into the buffer
  constructor:** moving a solver state of size `S` into the buffers makes a fresh-buffer step
  allocate `W + S + R`. A mutant that builds a solver inside the step allocates `b_shared = S + R`
  on shared buffers and `b_fresh = W + 2S + R` on fresh buffers, so `b_shared / b_fresh` stays
  below `1/2` whenever `W > R`, and the mutant survives `b_shared ≤ b_fresh ÷ 2`. Assert
  `b_shared ≤ b_buffers ÷ 2` beside it, where `b_buffers = W + S` is the allocation of building
  the buffers, so the mutant does not count `S` twice in the denominator (U round 1, *an audit of
  a Vlasov solver package*)
- **`merge` of a `NamedTuple` with a value of a small `Union` type:** calling
  `merge(work, (; solver))` widens the result to the abstract `NamedTuple` when `solver` has a
  two-element `Union` type, such as a solver from the solver package's `init`. Downstream steps
  then infer `Any` or `Tuple{Any, Any}` and add runtime dispatches in `run!`, while value tests
  pass. Build the tuple in a barrier helper `_with_solver(work, solver) = (; work..., solver)` so
  Julia union-splits the `Union` into concrete `NamedTuple` types, and pin `@inferred` on the step
  callers that build fresh buffers (U branch verifier after round 1 PASS, *an audit of a Vlasov
  solver package*)

## A tool that reads files or a tree

- a path with a trailing `/`, and `.`
- a nested file with the same name as a top-level one, both reached and not reached
- a file or a `Project.toml` that is missing
- a tool with several output paths whose guard checks only one: a missing second directory fails
  the run after the first file is written, so a failed run still writes (A1 round 1, the move of
  a generated bibliography)
- a value read from `git` on the depth-1 checkout of `actions/checkout`, where `git log -- <path>`
  returns HEAD for every path; and the same code in a tree with no `.git` or no `git` (S, *Collect
  the TikZ figures in the figure repository*)
- a test that breaks only one of several external calls, so a mutant that silences another one
  survives (S, *Collect the TikZ figures in the figure repository*)
- a comment or a string that looks like code
- a qualified call (`Module.f`), a macro with a module prefix, and a broadcast call (`f.(x)`)
- a short-form definition with a return type or a `where` clause, `f(p)::Bool = …` and
  `f(p::T) where {T} = …`: its head is not a call, so a rule that takes "an assignment whose first
  child is a call" as the definition misses it and reads the whole file as its scope (J4a round 1,
  *Strengthen the Julia coding layer of the harness*)
- an order that a test sees only because a hash set happens to hold it: a mutant that drops the
  `sorted` of two keys was caught in about one run in two. Fix the hash seed of the run under test
  and give it enough keys that the set order differs from the sorted one (J7a round 1, *Strengthen
  the Julia coding layer of the harness*)
- a second read of state that the first read already holds: `gone()` listed the gate directory,
  then listed it again for the message, so a directory that became unreadable in between gave a
  claim the first read did not support. Compute the answer from the one read (J7a round 1,
  *Strengthen the Julia coding layer of the harness*)
- a line number that belongs to another file than the one read
- one violation that prints two lines, and many violations that print one
- a file name that follows another pattern than the one the rule names, such as `<p>_tests.jl`
  beside `src/<p>.jl` (part B replay)
- a line the pattern should match but for indentation or a trailing comment, such as
  `function f end  # note` (part B of the base package)
- a pattern with a literal `\n` over a text file that the Windows runner checks out with CRLF
  endings: it matches nothing there, and only the `windows-latest` job goes red (M, *Collect the
  TikZ figures in the figure repository*)
- a file read in text mode: Python's universal newlines turn CRLF into LF before a strict check
  sees it, so a CRLF test on a string passes and a CRLF file passes too (D1 round 1, *Unify the
  agent configuration*)
- a strict parser that replaces a YAML reader: a lone CR, NUL or another control character, a
  C1 or line-separator character, or a space or tab at the edge of a value, which YAML reads
  differently and the port accepts (D1 verify 2, verify 3 and the verifier, *Unify the agent
  configuration*)
- a port whose messages print a parsed value: the source language spells a list, a mapping entry
  and a float its own way (`["a"]` against `Any["a", 1]`, `Pair{Any, Any}(…)`, `1.0e10`), and a
  fixture of strings only shows none of it. Run a differential over the value classes, not only
  the fixtures (P1 round 1, *Make the Harness enforce strict Python*)
- a decided edge on a parsed value that the port checks for one node kind only: a YAML 1.1
  conversion recorded for a mapping value and not for a list item or a key. Test the edge in each
  place a value can stand (P1 round 1, *Make the Harness enforce strict Python*)
- a malformed configuration file or one that is not UTF-8: a traceback exits 1, which the
  subcommand contract reserves for "changes to make" (D1 round 1, *Unify the agent configuration*)
- a well-formed file with a value of the wrong type, such as a list or a table where a string is
  expected: a membership test raises `TypeError`, a traceback that exits 1; check the type before
  the value (Q round 1, *Unify the agent configuration*)
- a JSON file nested deeper than the parser reads: `json.loads` raises `RecursionError`, which is
  not a `ValueError`, at a depth of about 1000 on Python 3.11 (P1 round 1, *Publish the harness
  as ResearchHarness*)
- an input record whose list is empty: a check written as `all(… for k in keys)` is true on `[]`,
  so the record passes, and the step that the list should limit runs on everything. Check that the
  list is not empty (J8b round 1, *Strengthen the Julia coding layer of the harness*)
- two inputs joined by a key, checked in one direction only: every grade names a draw of the
  audit, but a draw of the audit with no grade drops out without a message, and the total counts
  only the draws that it sees. Check the join both ways (J8b round 1, *Strengthen the Julia coding
  layer of the harness*)
- a write check that tests only for write access: a target whose bytes stay and whose mode
  changes needs a `chmod`, which needs the owner, not write access (P1 round 1, *Publish the
  harness as ResearchHarness*)
- a rule over a directory named by an environment variable, compared as written: a path below
  its real location (`/private/tmp/…` for a `TMPDIR` under `/tmp` on macOS) passes; compare the
  resolved path too (P4 round 1, *Publish the harness as ResearchHarness*)
- a fix that changes how a file is read: it can remove a rejection that the old read gave for
  free, such as a lone CR read as a line break (D1 verify 2, *Unify the agent configuration*)
- a path the sandbox denies: `Path.is_file()` raises on Python 3.11 and returns `False` on 3.12
  and later, so an `except OSError` around it never runs there; check with `stat()` and test
  with `stat` patched (D1b round 1, *Unify the agent configuration*)
- a file mode that the code sets explicitly, tested under the default umask: 022 already gives
  0644, so a case for "a new file is 0644" passes with the explicit mode deleted; run the case
  under a umask of 077 (M round 1, *Unify the agent configuration*)
- a finish that quotes a critic's reproducer: the critics' probes live under the home directory,
  so the quoted path is a home path that the leak gate refuses; quote the probe by its file name
  (M finish, *Unify the agent configuration*)
- a test literal that spells a home directory with a user name, `/Users/<name>/…`: CI's
  gitleaks rule `home-path` admits only `/Users/me` and `/home/example`, the pre-push hook checks
  a branch with `harness leaks` only, which does not flag it, and the job scans every commit of
  the branch, so a fix at the head does not clear it. Spell `/Users/me` from the first commit (M5
  gate, *Sandbox the agent frontends*)
- a new file read in a check of a shell command, placed by its spec in the new check's module: the
  probe case *file-system reads outside paths.py* refuses a read outside `hooks/guard/paths.py`
  that its `READS_ALLOWED` does not list. Put the read in `paths.py`, memoised per process, and
  name it in that module's docstring (M5 round 1, *Sandbox the agent frontends*)
- a bound tested only on its refusing side: a case for "nine is refused" and none for "eight is
  accepted" lets a mutant that refuses eight survive (D1b round 1, *Unify the agent
  configuration*)
- a rule over a directory tree tested at one depth: a case for `rules/a/x.md` and none for
  `rules/a/b/x.md` lets a mutant that refuses only one level survive (O2 verify 4, *Unify the
  agent configuration*)
- a test fixture `HOME` placed directly in the temporary directory: with `TMPDIR` unset, as on a
  Linux CI runner, its parent is `/tmp`, and a rule keyed on the parent of `HOME` changes; put
  `HOME` one level down (E1a round 1, *Publish the harness as ResearchHarness*)
- a stub of a system tool that prints the same on every system: a script that branches on the
  system then passes its other system's form too. Make the stub print what that system's tool
  prints, such as the 15-character name of Linux `ps -o comm=` (C1 round 1, *Synchronise the
  machines with chezmoi*)
- a test fixture that runs `git` with the caller's environment: inside a git hook, `GIT_DIR`
  names the caller's repository, so the fixture's `init`, `add` and `commit` land there; drop every
  inherited `GIT_*` (E1a round 1, *Publish the harness as ResearchHarness*)
- a test of a git hook that links its tools from the PATH: inside a real hook git puts its exec
  path first, and Apple's `git` started from a link to that copy cannot find `git-upload-pack`.
  The test passes in CI and in the suite and fails inside the push; run it once with
  `git --exec-path` first on the PATH (P7, after the merge, *Publish the harness as
  ResearchHarness*)
- a guard that turns a reader's failure into a warning: a pre-parse of its own accepts what the
  reader rejects (a UTF-8 BOM), and a list of exception types misses one the reader raises
  (`TypeError` from a list placeholder); wrap the reader's own call, and test each input class
  that reaches it (D2 verify 2 and verify 3, *Unify the agent configuration*)
- a guard that matches a command word with one literal space (`startsWith('rtk ')`): a tab or
  several spaces after the word, or white space before it, hides the rest of the command; match
  `\s+` and test a tab (P7 round 1, *Publish the harness as ResearchHarness*)
- a new value in a column of fixed width: a name as long as the width runs into the next column,
  and a test that lists only the old, shorter values cannot see it (G1 round 1, *Faster test
  suites for the learning package and the optimiser package*)
- a `HOME` before the first install, where a directory that the install creates does not exist
  yet: a dry run that reads it exits before it prints its warnings (N2 round 1, *Unify the agent
  configuration*)
- a check over commits that reads only their content: a file name that holds a leak, added by one
  commit and renamed by the next, passes; check the paths a commit adds too (E2 round 1, *Publish
  the harness as ResearchHarness*)
- a flag added to a `git` call for one input class (`-m` for a merge, `--root` for the root
  commit), with no case of that class: removing the flag survives (E2 verify 2, *Publish the
  harness as ResearchHarness*)
- a base fixture changed under an older mutation case: the case now breaks two rules, so it no
  longer isolates the check it names, and only another case still covers that check. After a
  fixture change, read each mutation case's output for the one line it expects (G4, *Faster test
  suites for the learning package and the optimiser package*)
- a case for "the checks count this result as wrong" that restates the accepted values in the
  test: a check that starts to accept the result survives; pass the result through the checks'
  own code (P3 round 1, *Publish the harness as ResearchHarness*)
- a refusal of one directory compared by path, even resolved: a case variant on a file system
  that ignores case, and the macOS firmlink below `/System/Volumes/Data`, name the same directory
  and pass; compare by device and inode (C round 1, *Ship the dotfiles kit in the harness*)
- a write to a path that holds something other than a regular file or a link: `write_bytes` on a
  FIFO blocks for ever, and a file that cannot be read raises `PermissionError`, a traceback that
  exits 1; check the kind before the open, and turn each `OSError` into the contract's exit 2
  (C round 1, *Ship the dotfiles kit in the harness*)
- a directory listed with the shell globs `*/` and `*.ext`: neither matches a name that starts
  with a dot, so a hidden entry is skipped in silence while the text says that every entry is read
  or reported. List with `* .[!.]* ..?*`, state the read set as a closed list in every text, not
  as "every other" with examples, and test one hidden entry, one `..x` entry and one entry outside
  the list at each level, compared with a model of the read set (K1a round 1 and verify 2,
  *Sandbox the agent frontends*)
- a name matched without case against a set that holds a reserved exact name: a file
  `Default.store` folds onto the reserved `default` and shadows it. Match the reserved name
  exactly and only the others without case, and test the two names side by side (K1a round 1,
  *Sandbox the agent frontends*)
- a file's first line read by a POSIX shell command substitution: `dash` drops a NUL byte in
  silence, so a line with a NUL byte reads as another value. Count the NUL bytes before the read
  and treat such a line as empty or malformed (K1a round 1, *Sandbox the agent frontends*)
- a path named in a message that promises one line: a name that ends in or holds a newline splits
  the message. Write the path with `!r`, and test a directory name with a newline (K1b round 1a,
  *Sandbox the agent frontends*)
- a path that is read as a directory and holds a regular file: `exists` and `is_dir` differ there,
  and a case without such a file passes either test. Decide what a file at the path gives, and
  test it (K1b round 1b, *Sandbox the agent frontends*)
- a list file whose line splits a name from a path at the first white space, read back by a
  launcher that refuses white space in the path: the path holds the home directory, so on a home
  with a space every line is refused. Take the rest of the line as the path, and test a home with
  a space (K2a round 1, *Sandbox the agent frontends*)
- a name derived from the last component of a path: `/` and `~/` have an empty last component,
  which gives a name with nothing after its prefix. Refuse such a path, and test `/` and `~/`
  (K2a round 1, *Sandbox the agent frontends*)
- a last path component computed two ways: a string split sees `.` in `/.` and `~/.`, while
  `PurePosixPath(...).name` gives `""` and `~`, so a check by the one admits what the name by the
  other refuses. Compute the component once, and test `/.` and `~/.` (K2b round 1, *Sandbox the
  agent frontends*)
- a check run as the first stage of a shell pipe: the pipe's status is the last stage's, so a
  translator that reads no output as "all is well" turns a missing or failing check into a pass;
  run the check from the translator and turn its exit status into the answer (G2 round 1, *Add
  the Antigravity frontend*)
- a renderer that splits the output of another renderer again: a fence matched as exactly `---`
  misses the `---\r` that the first renderer keeps from a CRLF source, and the whole install
  raises; read the first renderer's parsed values, or accept both fences (G2 round 1, *Add the
  Antigravity frontend*)
- an exemption of one entry of a JSON file matched on a joined path string: keys are joined
  unescaped, so a sibling key `kaimon.x` or a top-level key `a.kaimon` matches the prefix too;
  exempt by the entry's place in the parsed object (G3 round 1, *Add the Antigravity frontend*)
- a merge into a JSON file that the user also edits: `json.loads` keeps the last of two equal keys,
  so the merge drops the earlier value in silence; collect the keys of each object while it is
  parsed, and exempt the entry that the merge replaces anyway (G3 verify 2 and after it, *Add the
  Antigravity frontend*)
- a second parse of the same text for another purpose: the guard of the first parse
  (`RecursionError` → exit 2) does not cover it, and a hook that builds objects lowers the depth
  at which it fails; guard each parse, and test it with the parse patched to raise (G3 verify 3,
  *Add the Antigravity frontend*)
- a merge into a file that another program writes, dumped again with the merger's own separators:
  a file that the other program writes minified changes its bytes on every merge, so each install
  reports a change and makes a backup; test a merge of a file that already holds every rule (G5
  round 1, *Add the Antigravity frontend*)
- an empty base in a `git diff BASE...HEAD`: git reads `...HEAD` as `HEAD...HEAD`, so the diff is
  empty, a selection of changed paths selects nothing, and the run passes on no evidence. Refuse
  an empty base, and pass `--end-of-options` before a base that starts with `-` (T1 round 1,
  *Make the Harness enforce strict Python*)
- an error located by a second walk of the text in another order than the parser's: `json` raises
  a duplicate key at the first object to *close*, and a locator that takes the first repeat in text
  order names the line of an outer object's repeat with the inner key. Mirror the parser's order,
  and test an outer and an inner offence in one text (B1 round 1, *Make the Harness enforce strict
  Python*)
- a spec check that reads the standard output of a command whose option sends the lines elsewhere:
  `harness test --log FILE` prints only the `BAD` lines and the summary, so a check that greps the
  part lines from the output fails on every head. Read the option's help before a check rests on
  the output, and grep the file that holds the lines (B3, *Make the Harness enforce strict Python*)
- a scan that reads every refusal of a plan as "nothing there": a refusal for another cause, such
  as a `settings.json` that is not JSON, hides a layer that is on disk, and no other check reports
  it. Catch only the refusal that means absence, report every other one, and test a refusal with
  the layer on disk (S1 round 1, *Make the Harness enforce strict Python*)
- a spec check that compares files rendered in two scratch directories byte for byte: a rendered
  file names its own directory, so the files differ on every head. Write each directory as one
  placeholder before the compare (S1, *Make the Harness enforce strict Python*)
- a spec check that holds a backtick: the check list is delimited by backticks, so the check
  splits into pieces that the shell cannot parse. Match the backtick with `.` in an `-E` pattern
  (S1, *Make the Harness enforce strict Python*)
- a spec check that asserts an artifact's presence and its count but not the relation its clause
  names: `d1_files.sh` found the symbolic `@safetestset` line and counted 24 of them, while the
  clause said the line is "in the `slow` group" and the head had it in `core`, above the guard.
  The gate passed on a head that broke its own clause. Compare the line's number with the guard's,
  and run the check on both heads so it is shown to separate them (G round 1, *Revive the
  multisymplectic package*)
- **a check that a symbolic link stays inside a tree, on `link dir / readlink` normalised:** it
  keeps the archive's top-level name, which the move renames, so `../../<top>/bin/node` passes.
  Check the invariant — after the move, every link resolves inside the new tree — lexically on
  the target as written, its leading `..` against the link's depth below the tree, in place of the
  resolved check (G5 verify 2, *Synchronise the machines with chezmoi*)
- a checker's list of the files that an installer writes, when the part adds a new installed file:
  the checker keeps refusing or ignoring the new file, and no case of the part reads the list. Grep
  every list of installed names for the new file's siblings (E1 round 1, *Make the test suites
  fast without losing scrutiny*)
- a second parse of the same text with a stricter parser: `JuliaSyntax.parseall` throws on a
  warning that `Meta.parseall` accepts, so a statement the first parse let through crashes the
  checker where it should report a violation. Give the second parse the first one's tolerance, or
  derive both readings from one tree, and add a case with such a statement (B round 1, *Make the
  test suites fast without losing scrutiny*)
- a cleanup of what a failed step made, wrapped in `contextlib.suppress(OSError)`: a directory
  that cannot be removed, such as one of mode 0500 that a sandboxed program left, stays without a
  word, and the next run of the same name is refused as "exists". Keep the first cause as the
  refusal and write one line that names the path and the error (G3c round 1, *Sandbox the agent
  frontends*)
- a start-up cleanup that removes a stale directory with `shutil.rmtree`, where an earlier run with
  the same key, such as a reused PID, can have left the user's work there: it deletes that work
  without a message. Remove an empty one, move a non-empty one aside to a new name and write one
  line that names both paths (G3c finish 1, the verifier)
- two renames around a step, with an `except` that names only the step's own errors: an `OSError`
  of a program start between them escapes the rename back, so the object stays at the
  intermediate place and the caller gets a traceback. Catch `OSError` with the others, and test a
  program that cannot start between the renames (G3c round 1)
- a `finally` that unlinks a path that the run made, where another file can lie at that path, such
  as a directory: the unlink raises and replaces the error that the `try` raised. Refuse such a
  path before the `try`, or keep the first error (G3c round 1)
- a recovery text for a state that a routine command destroys: `git worktree repair` brings back a
  worktree that was moved, but once `git worktree prune` or `git gc` has run, the admin entry is
  gone and only the files and the branch remain. Name that command in the text, and give the way
  back after it (G3c verify 3)
- a regular expression passed to `awk` through `-v`: `awk` processes the escapes of a `-v`
  value, so gawk turns `\(` into `(`, which the expression reads as a group, and a check that
  looks for a literal `(` fails on a correct tree. Pass the expression through the environment
  and read it as `ENVIRON["re"]`, and run the check once on a tree that must pass (build round 1
  of the integrator package's projection reset, the spec's check script)

## A step that runs a user's script

- a `Module()` built to run the script, which has no `include` and no `eval`: a script that includes
  a helper beside it, or uses `@eval`, fails (E1, *Collect the TikZ figures in the figure repository*)
- an exception from a nested `include`, which arrives in one `LoadError` per level: an unwrap of
  one level turns an `InterruptException` into the step's own error (E1, verify 2)
- a keyword that no caller passes, with a layout tuned for its default only (M, *Collect the TikZ
  figures in the figure repository*)
- a test that matches the captured output of a `Base.julia_cmd()` subprocess: on CI the command
  carries `--color=yes`, so ANSI codes split the text the pattern expects, while a local run with no
  TTY passes. Run the test with `--color=yes` too (C1 fix 2, *Collect the TikZ figures in
  the figure repository*)
- a selection handed to parallel workers in the order that one input path builds it: the stated
  order holds for a named selection and a group, but `affected` adds the files in the order of the
  diff. Put every path's result in the stated order before the hand-off (I1, *Faster test suites
  for the learning and optimiser packages*)
- a scratch name keyed on the clock alone, such as a stamp to the second: two runs started
  together share it, and one run removes the other's files. Give each run a `mktempdir` (I1)
- a child started in a session of its own (`start_new_session=True`, `detach = true`): only the
  path that the parent handles, often SIGINT alone, stops it, so a SIGTERM or SIGHUP of the parent
  leaves it as an orphan that holds no lock and no limit. Pass each signal that the parent receives
  on to the child's process group, and record SIGKILL as a limit (T1 round 1, P3, *Make the
  Harness enforce strict Python*)
- a test that a killed child is gone, run straight after the box or the suite returns: on macOS
  `kill(-group, 0)` fails for a group that holds only an unreaped zombie, while `kill(pid, 0)`
  still finds the zombie, so the check fails by chance under load. Wait for the reap with a bound,
  as `timedwait(() -> !alive(pid), 5.0)` (P5 critic, *Make the Harness enforce strict Python*)
- a PID read from a Julia `Process` after a call that yields, such as `close` of a pipe end: a
  program that ends at once is reaped in between, and `getpid` throws `ESRCH`. It failed 2 runs in
  300 on macOS and three cases on the Linux runner. Read the PID straight after `run`, and test a
  program that ends at once in a loop (P5 CI, *Make the Harness enforce strict Python*)
- a message read from another tool's error text by a marker, tested only on the marker's shortest
  form: JuliaSyntax marks a one-character span `└ ── reason` and a wider one `└────┘ ── reason`,
  so a split at the first `──` keeps part of the marker. Test each form the tool prints, and split
  at the separator with its spaces, ` ── ` (P7 critic, *Make the Harness enforce strict Python*)
- a signal handler that raises inside a wait on a child: Python's `subprocess.run` then sends the
  child SIGKILL, and a git killed so leaves its `index.lock`, so every later run defers without
  end. Set a flag in the handler, pass the signal on to the running child, let it end, then stop;
  test that no lock is left after a SIGTERM during the child (P2 round 1, *Make the Harness enforce
  strict Python*)
- a port of a shell script whose program cannot start: the shell printed "not found" and ran the
  next check, but `subprocess.run` raises `OSError`, a traceback past every check and the refusal
  line. Catch `OSError` at each start as a failed check with one line, and test a missing and a
  non-executable program (P2 round 1)
- a child's output read with `text=True`: Python decodes it as strict UTF-8, so one byte that is
  not UTF-8 gives a `UnicodeDecodeError` traceback, and the child's error lines are lost. Pass
  `errors="replace"`, and test a child that writes such a byte to each stream (G3b round 1,
  *Sandbox the agent frontends*)
- a command that reads `Path.cwd()`, run from a directory that was removed, such as a worktree
  that the agent removed while it stood in it: `FileNotFoundError` gives a traceback and exit 1,
  which can also be the status of a dry run. Raise the command's own error with one line, and
  test a removed working directory (G3b round 1)
- a timeout of `subprocess.run` with captured output: the `TimeoutExpired` holds what the child
  wrote so far, and a caller that raises its own error drops it, so the child's last progress line
  never reaches the user. Write `e.stderr` on before the error: it is bytes even with `text=True`,
  and `None` where the child wrote nothing, so decode it with `errors="replace"` (G3b round 1)
- a CI stub written at the path of a program that the same job then runs for real: the
  stub `exit 0` at the environment's interpreter, made before `bin/harness render`, is an
  interpreter that starts, so `bin/harness` runs on it, every rendered unit is empty, and
  `systemd-analyze` reads each one as masked. Write the stubs after the steps that run the real
  program, and run the changed CI job before the finish (P2 finish, *Make the Harness enforce
  strict Python*)
- a CI step that pipes its check into `tee`: a step with no `shell:` runs as `bash -e {0}`, without
  pipefail, so the pipe returns the status of `tee` and a failed check passes the job. Set
  `shell: bash`, which adds `-o pipefail`, and run the step on a mutant that fails the check (J4a
  round 1, *Strengthen the Julia coding layer of the harness*)
- a timeout on a wrapper that starts the real program, such as `srt … -- git …`:
  `subprocess.run` kills only the wrapper, and the program keeps running and writing after the
  caller gave up and cleaned up. Start the wrapper in a session of its own and kill its process
  group on the timeout, or decide the edge in the spec (G3c round 1, *Sandbox the agent
  frontends*)
- a payload value passed to git as a positional argument, such as a worktree or branch name: git
  reads a value that begins with `-` as an option, so `-f` becomes `--force` and `-m` renames the
  current branch. Refuse a leading `-` where the value enters, before any git runs, and test `-f`,
  `-m` and `--force` (G3d verify 2, *Sandbox the agent frontends*)
- a guard against a second signal placed in the handler of some of the signals that start a stop:
  a handler that sets `SIG_IGN` passes that disposition on through `exec` to every later child,
  and a stop that a timeout or another signal began is not guarded at all. Block the signals for
  the duration of the stop itself (`signal.pthread_sigmask`) and restore the mask in a `finally`,
  or record the window as a limit. A child started inside the block keeps the mask through `exec`,
  so start no child there; test each pair of first event and second signal (G3d verify 2 and
  finish, *Sandbox the agent frontends*)

## A lint cleanup

- a deleted unused binding whose right side was the only reader of a value computed further up,
  which is then computed and never read (N6, `FIELDS` in *Clear the remaining fatou findings*)
- a family of near-identical blocks that the task names by a count, while the section's `Files` glob
  matches fewer members than the count: the block outside the glob keeps its copy, and the branch's
  CHANGELOG then claims the whole family went. Find the family by its interface — `<: Cache{`,
  `function Cache(` — not by the glob (P43, *Rewrite the reduced basis packages*)
- a statement the section says stays, deleted with the guard it sat behind: a `@warn` or an
  `@assert` on the right of `show_status && …` reads as diagnostic output, but the audit that names
  it as a later part's defect makes it a thing to keep — the guard goes and the statement stays
  (B, the plan that revives the multisymplectic package)
- new code in a module that a generated suppression record covers: a per-file ignore table or a
  type-checker baseline written by the same branch suppresses by file and code, so the branch's own
  new lines pass with findings that the rule for new code forbids. Check the lines that the branch
  adds with the generated record removed (Q1 round 1, *Make the Harness enforce strict Python*)
- a `# noqa` that the branch writes on its own line: ruff honours it, so a check of the added lines
  with the generated records removed still passes. Run that check with `ruff check --ignore-noqa`,
  or count the added `# noqa` comments in the diff (G3d round 1 and verify 3, *Sandbox the agent
  frontends*)

## A migration of tests or of text

- a page sentence, or a decided edge, that has `@docs` render a name which moved to another package:
  Documenter keeps only docstrings defined in a module listed in `makedocs(modules = …)`, and adding
  the owner to `modules` makes `missing_docs` cover every one of its docstrings; link to the owner's
  manual instead, and check any claim about a block with
  `Documenter.DocSystem.getdocs(binding, Union{}; modules = [the package])` (M10 verify 2, the plan that
  simplifies the optimiser package and the learning package)
- a `[compat]` bump of a dependency whose docstrings the manual renders through `@docs` or
  `@autodocs`: the new version's docstrings bring their own `@ref` links, and a target that the
  manual does not render fails the build where `:cross_references` is a hard error, while the
  suite stays green. Check the pull request's Documentation workflow on such a head (or build the
  docs in any session other than `julia-builder`), and link to the owner's manual through
  `InterLinks` and an explicit `ExternalFallbacks` entry with `automatic = false`, not through
  more `@docs` entries, which pull in the owner's API link by link (R2 verify 2, the plan that adds
  order and stability diagnostics to the tableau package)
- a set of lines that the spec defines by greps: the same fact also stands as a code literal
  (`claude`, `opencode` and `omp`), in another word order ("OpenCode and oh-my-pi" alone), and
  across a line break, and no grep sees those; read each page for the fact itself (G4 round 1,
  *Add the Antigravity frontend*)
- doctests in the manual pages, not only in the docstrings
- a tolerance or an API that answers on the session's Julia and not on the `[compat]` floor:
  `eps(::Type{ComplexF32})` returns a value on 1.13 and raises a `MethodError` on 1.12, so a device
  test that uses it errors in CI's `min` job while every local run is green (J round 1 and verify 2,
  *Design the solver package*). Run the floor once per part, and write `eps(real(T))` wherever `T`
  may be complex.
- a new `test/Project.toml` that makes `Pkg.test()` write a `test/Manifest.toml` the
  `.gitignore` does not name
- a renamed file whose old name stays in a comment under `src/`, `ext/` or `scripts/`
- a relative path in a document that moves to another depth, such as a README that goes one
  directory deeper: the path resolved from the old place and names nothing from the new one, and
  a fix that drops the `../` is still wrong. Resolve every relative path of a moved file from its
  new place with `test -e` (B2 round 1, the move of a bibliography tree)
- a removal of every citation of a directory, checked by its path only: a citation by the bare
  file name (`Loop-Benchmark.md`) or of a page in a subdirectory (`settings/settings.json.md`)
  survives; grep for the file name of every page below the directory (P6, *Publish the harness as
  ResearchHarness*)
- a CHANGELOG entry that states more than the change, or rewrites an old entry
- an entry that the source already marks closed or withdrawn (planning, *Move the open issues*)
- an entry longer than the one-sentence field of the target form (planning, *Move the open issues*)
- a generated copy of the source that `.gitignore` names, such as `docs/src/releasenotes.md`
  (planning, *Move the open issues*)
- a stale copy of the source under `.worktrees/` or `.claude/worktrees/` (planning, *Move the open
  issues*)
- a local path, such as `Tasks/…`, inside the moved prose (planning, *Move the open issues*)
- a value on `origin/main` that a plan-wide rule would rewrite, such as an existing `[compat]`
  bound in `test/Project.toml`. The default answer: the rule reaches only what the part adds or
  moves. In a `[workspace]` the test bound also holds the versions that the tests resolve, so a
  wider bound changes what CI runs (M5 and M1, *Unify the test suites*)
- a removed `test/` or `docs/` bound that was narrower than the root's: the tests now take what
  the root admits, a newer release or the root's floor. Only a fresh resolve with no
  `Manifest.toml` shows it, because a worktree's ignored manifest pins the old versions; pin the
  root's floor as well (R16 and A4, *Unify the test suites*)
- a floor raise whose `test/` or `docs/` environment needs a package that releases in a later
  gate: the environment cannot resolve, and a required check such as `Doctests` that
  instantiates it goes red. Read the required checks and each environment's deps before the
  gate order is fixed; two packages that need each other's release form a cycle that only a
  bypass merge or a temporary `[sources]` pin breaks (W2, *Make the base package's stubs public*)
- **a floor raise past the registered `julia` range of a test-only floor:** a port raised
  `[compat] julia` from 1.12 to 1.13, and `test/Project.toml` kept `JET = "0.10.1, 0.11, 0.12"`.
  The registry admits JET 0.10 and 0.11 on Julia 1.12 only, so on 1.13 the Downgrade job's
  `forcedeps` check resolved 0.12.0 and failed on the floor 0.10.1. The suite, the critics and
  every other job passed, because they resolve the newest version. Read each floor of the root,
  `test/` and `docs/` environments against the registry's `julia` range of that floor version
  (`tar -xOf <tarball> <L>/<Pkg>/Compat.toml`), and raise each excluded floor to the first series
  the registry admits (NI1, the gate after the finish, *Port the solver consumers to the solver
  package*)
- a test cut to bring CI jobs under their time limit, judged by one testset's share: the local
  share differs from the share on the slowest runner, so a local bound on the whole file misses,
  and with the dominant testset cut the rest of the suite still fills the job. Read the whole
  job's time on each runner of the last CI run, and sum the testsets before the cut one, before
  the spec sets its bound (P, *Revive the multisymplectic package*)
- a floor raise that moves the CI `min` job onto a Julia where a timing check goes red, such as
  Aqua's 30 s persistent-tasks limit while a Makie extension precompiles on 1.11: run the quality
  tests on the new floor itself, not only on the newest Julia (W3, *Make the base package's stubs
  public*)
- a removal of code from a package: a helper whose only callers the removal deletes stays behind
  as dead code, such as a script utility's functions. Grep each function of every file that lost
  a caller, with `git grep -w` (E finish, *Move the Hamiltonian and Lagrangian networks*)
- a removal checked by a name grep: a sentence that still claims the removed thing through a
  citation key alone, such as `[greydanus2019hamiltonian](@cite)` among the package's
  architectures, which no name pattern matches (E round 1, *Move the Hamiltonian and Lagrangian
  networks*)
- a removal of one of two routes to one server: a case of the removed route counted as covered by
  a case of the kept route that runs only in this process or as a unit call, so the check through
  a real server is lost, such as a 70 KiB request to a real broker over the removed Unix socket,
  whose only TCP twin was an in-process case. For each removed case, name the kept case that runs
  the same request through a real server, and port the case where none does (W3 round 1, *Reach
  the worktree broker under agentbox on Linux*)
- a *Tests catch* item that names a check outside the mutant's domain, such as a reachability
  test that walks only `test/` named for a file left in `src/`: run the named mutant against the
  named check while the spec is written (E round 1, *Move the Hamiltonian and Lagrangian networks*)
- a floor raise that moves the CI `min` job onto a Julia whose LLVM crashes on an architecture the
  local machine lacks, such as LLVM 16 on x86_64 aborting on a vectorised `BFloat16` conversion on
  1.11 while every aarch64 run passes: a local suite on the floor cannot show it, so the PR's `min`
  job on each runner architecture is the check, and a red `min` after a PASS is read before the
  part is called done (X, *Make the base package's stubs public*)
- a floor raise under an `[Unreleased]` heading that holds an earlier bullet naming the old floor
  value: the new bullet makes the old one false. Read the whole unreleased section, not only the
  added bullet (W3 of the integrators' base package, *Make the base package's stubs public*)
- **a floor raise that makes a `KNOWN_ISSUES.md` entry false:** an entry of kind `upstream`
  describes the behaviour of the old floor version. The integrators' base package 0.7.5 asserts the
  concrete `SolverStatus{R}` of a step, so an entry that says the step "infers the abstract
  `SolverStatus`", measured on 0.7.4, became false when the floor became 0.7.5. For each `upstream`
  entry that names the raised package, read the entry against the new floor's source, or measure
  it again (NI2c, *Port the solver consumers to the solver package*)
- a shrunk exception list whose members are still described away from the list: a printed
  message that gives one reason for every member, or a template header that counts or names
  them. Grep the tool's output strings and the installed templates, not only the comments beside
  the list (W, *Collect the TikZ figures in the figure repository*)
- a `main` that changes a file the branch moves: on a rebase, rename detection carries main's new
  hunk into the moved copy, where its relative `include` no longer resolves, and main's new
  comments name the old path. Read `git diff <base> origin/main` for each moved file before the
  finish round (E, *Faster test suites for the learning package and the optimiser package*)
- an earlier `[Unreleased]` bullet that quotes a time or a count the change supersedes, such as
  "takes 218 s" for a sweep the part cuts (D, *Faster test suites for the learning package and
  the optimiser package*)
- a plan whose collisions row allows a shared `CHANGELOG.md` "added lines only", while the part's
  move makes earlier `[Unreleased]` sentences false: the plan row and the changelog rule then
  contradict each other, and the builder can keep neither. Decide it in the spec: in-place
  corrections of the sentences the move makes false, inside the base's `[Unreleased]` section only,
  with a list of the stale phrases (base finds each, head none) and a range guard over the
  `git diff -U0` hunk headers (C round 1, *Make the test suites fast without losing scrutiny*)
- a name that a case-sensitive search misses, such as an organisation in lower case inside a
  host name: search the names with `-i` (D3, *Unify the agent configuration*)
- a rewritten line that removes the only introduction of a term, while a later line that no
  search finds still uses it, or still states the fact the rewrite moved (D3, *Unify the agent
  configuration*)
- a removed message that told the user to do something, such as a warning to export a variable:
  the same instruction lives on in a note of another repository, which the part's grep does not
  reach (I round 1, *Unify the agent configuration*)
- a sister page of the one the part fixes, with the same instruction: grep every page in the
  *Files* domain for the old path, not only the page the plan names (D3, *Unify the agent
  configuration*)
- a claim about another tool's history, such as "the first release with X", written from memory
  or copied from older prose: the floor can be right while the reason is wrong. Read the release
  notes, and cite them beside the claim (F1, *Publish the harness as ResearchHarness*)
- a CHANGELOG entry for moved text that says "only" some sentences changed, while the move also
  adds headings or a linking sentence: a reverse pass of the oracle, which looks up each block of
  the new pages in the old text, lists every new block (F2, *Publish the harness as
  ResearchHarness*)
- a table column whose cells follow two rules, such as a *read by* column where one row counts
  a subcommand that reads the example profile and the other rows do not: trace what each
  subcommand reads, per source, and compare every row (F3, *Publish the harness as
  ResearchHarness*)
- a page that says what a subcommand does from its name, not its code: the skip conditions, the
  extra files it writes and the files it deletes are missing. Read the subcommand's body, not its
  help line
  (F3, *Publish the harness as ResearchHarness*)
- a security page that says a mechanism stops a write, while a command outside the sandbox, an
  excluded command, bypasses every list of the sandbox; and a rule for "outside the sandbox"
  that leaves out a condition, such as no redirection to a file (F3, *Publish the harness as
  ResearchHarness*)
- a command block of a setup page that calls a subcommand with a relative path, such as `harness
  render systemd/<unit>`: it works only from the checkout, and with a redirect it writes an empty file
  from any other directory. Follow the page from its top and run each block in the directory that
  the steps before it leave (F4, *Synchronise the machines with chezmoi*)
- a clause that expects a framework feature, such as an edit link, on a layout that drops it,
  such as VitePress's home layout: build the page and grep the output for the feature (J2b,
  *Publish the harness as ResearchHarness*)
- a check that reads its input from a container, such as `<main>`, that one page lacks: the check
  then skips that page in silence. Fail on an empty container (J2b, *Publish the harness as
  ResearchHarness*)
- a page that maps components to the places they serve, written from each component's main use:
  a component whose source names a second place is missing there. Derive the map from every
  place that each source names, by script (J5, *Publish the harness as ResearchHarness*)
- a clause that sets a size bound which a layout library cannot meet for the largest input:
  measure the largest graph with the library while writing the spec (J2c, *Publish the harness
  as ResearchHarness*)
- a graph whose edge labels a layout library places in a band beside the edges: a label nearer
  another edge than its own reads as that edge's. Check that each label's own edge passes
  through it (J2c, *Publish the harness as ResearchHarness*)
- a reworded error message in an upstream package: a consumer's `@test_throws` matches the old
  text by substring, so the consumer's suite goes red while every upstream test passes. In a part
  that must not change a value, keep the message and record the wording in `KNOWN_ISSUES.md`; grep
  each consumer's tests for the old substring before a rewording (N2b, *Simplify the optimiser
  package and the learning package for 0.9*)
- a fixture a nested `@testset begin` block assigns inside an enclosing `@testset for`: it assigns
  the *outer* variable, so every later testset reads the new value, and an expected value built from
  it can turn vacuous — a Lorentz acceleration whose field a preceding testset has already set to
  zero reads `[0, 0, 0]` and the assertion holds whatever the code does. Bind the nested block's
  field to its own name, or with `local`, and assert that the expected value is not itself zero
  (P13 verify 2, *Rewrite the reduced basis packages*)
- a new entry that copies the form of the file's older entries instead of the house rule: where a
  `KNOWN_ISSUES.md` uses `## KI-<n> · kind · problem` with prose, a new entry still takes
  `### K<n> · <problem>` and the four bullets, and takes the next `K<n>` that the known-issues
  rule gives, never the older scheme (P10 and P29, *Rewrite the reduced basis packages*)
- a new `KNOWN_ISSUES.md` number that `main` or an open pull request takes while the branch is open:
  the file says IDs are never reused, so the branch's entry reuses an ID on merge and the two
  entries conflict. Read the highest `K<n>` of `origin/main` and of the open pull requests' changes
  before the finish round, and merge `main` as a new commit, because a rebase needs the force-push
  (A verify 2 and finish, *Implement multi-modal symplectic autoencoders*)
- a `KNOWN_ISSUES.md` entry numbered after the highest ID *in the file*: an ID that one commit added
  and a later one removed is absent from the file and still taken, so the next entry goes above the
  maximum the file's history used. `git log origin/main -p -- KNOWN_ISSUES.md |
  grep -oE '^[-+]### K[0-9]+'` lists every ID the history used, removed ones included (P50 round 1a,
  *Rewrite the reduced basis packages*)
- a fix that rewrites a comment about dispatch from a critic's sentence, not from the methods: a
  subtype such as `Manifold <: AbstractMatrix` makes "an array" false. Write the comment from the
  method table (G10 verify 2, *Simplify the optimiser package and the learning package for 0.9*)
- a rewritten comment whose *other* clause still states the old behaviour: the round removed the
  history phrases and left "whose two element types are free" beside a bound of
  `T1 <: Union{T, Integer}`, which the fix's own grep for history phrases cannot see. Write every
  clause of a rewritten comment from the method table, and grep the claim's own words as well as the
  history (M2 verify 2, *Simplify the optimiser package and the learning package for 0.9*)
- a comment that says nothing calls a function, in the file that the part now makes its caller: the
  header claimed "nothing in the package, the tests or the scripts called it", and the finder's grep
  over `src/` and `ext/` never reaches a `test/` header. Read the header of a test file the part
  gives its first caller, or of the file whose prose the part rewrites (M2 verify 2, *Simplify the
  optimiser package and the learning package for 0.9*)
- a moved table marked with the version of the commit that first wrote its cells, while a later
  commit measured them again on a newer dependency: name the last measurement. `git log -S` on a
  cell finds the last change of the value, not the last run that reproduced it (G10 round 1b,
  *Simplify the optimiser package and the learning package for 0.9*)
- a moved block whose own directional reference — "the table above", "the section below" — points
  at the neighbours it had before the move: the verbatim-move rule keeps the words and makes the
  direction false, and a byte-comparison of the moved block calls that move correct. Read the
  directions a moved block carries, and re-point the phrase with the plan's leave (P18 round 1c,
  *Rewrite the reduced basis packages*)
- a decided convention that the part must state in prose, such as a quantity's relation to the
  figure a reader knows it from: a docstring clause is a clause, and a fix builder that reads the
  `Done when` checks as the only deliverable skips it while every code check passes. Grep the
  decided block's own words in the files that *Files* names, and assert them from a test, so the
  verdict does not rest on reading the docstring (P38a verify 2, *Rewrite the reduced basis
  packages*)
- a mutant whose `from` calls a local that the mutant's own `to` defines later, or never: the
  harness reports VALID and CAUGHT, but the kill is the `UndefVarError`, not the defect the mutant
  names. Read the failed assertion's message, and spell the mutant so its only change is the
  defect (M5, *Simplify the optimiser package and the learning package for 0.9*)
- a mutant reproducer that reads any failure of the test run as a kill, and never runs the tests
  on the unmutated tree: a test file that fails there for another reason — a dependency that
  today's resolution breaks, a missing helper, two files that clash in one module — reads as
  "every mutant killed". Run the tests once without a mutant first, and give a failure there an
  exit status of its own (J8a round 1, *Strengthen the Julia coding layer of the harness*)
- a round-off tolerance given as a constant relative factor with no derivation (`1e-9·n`): it
  accepts a real fraction at the domain's own scale (a stride of 100) and a whole step at 10⁹.
  Derive the bound from the roundings of the computed value, and test one input inside the bound
  and one outside (P38b verify 2, *Rewrite the reduced basis packages*)
- a moved test that gains a `Float32` run while its "must fail" guard keeps an absolute
  threshold: `> 1e-3` lay below the `Float32` pass bound `100 eps(T)/Δt ≈ 0.012`, so the guard no
  longer proved the pass check non-vacuous. Give the guard the pass bound of the same `T` (C1,
  *Move the Hamiltonian and Lagrangian networks out of the learning package*)
- a call site of a renamed function outside the directories the spec's count reads: the count over
  `src/ test/ docs/ scripts/` missed `README.md`, which holds the same call, and a count over the
  same four directories on the head reads a pass while the README still calls the old name. Count a
  rename over the repository with a `*.jl`/`*.md` glob, and keep the changelog out by name (M6
  round 1, *Simplify the optimiser package and the learning package for 0.9*)
- a test that cannot fail for the property it names: the accuracy's new testset said the result
  carries the loader's element type, and every case paired the loader with a model of the same type,
  so the two readings of the fraction agreed on all of them and the mutant survived. Add the mixed
  pair — a model of the other element type on the loader — that separates them (M6 round 1b,
  *Simplify the optimiser package and the learning package for 0.9*)
- a count of a set that the prose states, such as "runs three testsets", where the change deletes a
  member: the sentence keeps its number and the page is wrong in a way no test reads. Grep the
  sentence's own phrase from the delta's check (M6 round 1a, *Simplify the optimiser package and
  the learning package for 0.9*)
- a decided bound whose evidence was measured in another metric: the clause said "2e-6 absolute"
  while the audit's gradient column is a relative difference, and one `Float32` ULP already exceeds
  2e-6 at a value of 32, so no correct implementation meets it on gradients that reach 1e5. Read
  the metric of the evidence the decision quotes, and state the bound in that metric before the
  build (*M7 verify 2, the arbitrator's ruling, Simplify the optimiser package and the learning
  package for 0.9*)
- a testset moved into an existing `for T in REAL_ELTYPES` loop of a file that seeds once: the
  moved calls now draw from the stream before the networks the file already built, and a
  seed-dependent comparison elsewhere in the file flips (`projection_error(rs1) <
  projection_error(rs2)` at one seed in twelve). Give the moved calls their own loop after the
  existing ones, and keep the draw order (*M7 verify 2, Simplify the optimiser package and the
  learning package for 0.9*)
- **a test helper that stands for a reference value and copies the number instead of taking the
  constant as an argument:** a fix moved `newton_tolerance` into `testsetup.jl` and wrote
  `8 * eps(T)`, the current value of the oracle's `f_abstol`, so the clause that says "read
  `SOLVER_OPTIONS.f_abstol`" was met by copy, and the number cannot follow the oracle. Give the
  helper the options tuple (`f(T, SOLVER_OPTIONS)`), let the calling test file include the oracle,
  and test the helper on a second options tuple whose value differs, so a helper that ignores its
  argument fails (D verify 3 and 4, the plan that revives the multisymplectic package)
- **a mutant that only an error bound over a window can kill, where a boundary effect inside that
  window masks the term:** dropping the `∂L/∂u` term moved the `SineGordon` solution by `1e-3`, and
  the free boundary's own error travelled inward at `1/√c` and swamped it, so the bound over
  `3:end-2` gave `5.21e-3` clean against `5.77e-3` mutated. Bound the interior the boundary error
  has not reached by the final time (`7:end-6`), and state why that window is outside the boundary's
  reach (`D`, the plan that revives the multisymplectic package)
- a manual page's bare `@ref` to a name the package does not export: Documenter resolves a bare
  target through the package's exports, so the reference fails while the same name's `@docs` entry
  renders, and the explicit target, which names the binding's module, resolves. Build the docs before
  and after the page's edit and compare the two error sets: a `Documentation` job that is already red
  on the base hides the class a page adds (C3, the Hamiltonian and Lagrangian networks' package)
- **a generated page that grows past Documenter's `size_threshold` while every test stays green:**
  one `@autodocs Modules = [P]` on `library.md` renders every docstring the package holds, so a part
  that adds a page of them pushed it to 224 KiB against the 200 KiB default — `main` passed and both
  of the part's heads failed with `HTMLSizeThresholdError`, which no critic read for three rounds,
  because a `Documentation` job is not a required check. Split the page by source layer, each
  `@autodocs` with its own `Pages` list, and leave `size_threshold` alone; a file dropped from every
  `Pages` list is the mutant, and a local `makedocs` catches it through `checkdocs = :all` and
  `warnonly = Symbol[]`. Read the docs workflow on a head that adds docstrings (F verify 3, the plan
  that revives the multisymplectic package)
- a testset label that states more than the testset shows: a label claimed that no monolithic
  expression builds a two-integrator chain, and one builds at width 2, while every assertion of the
  testset passed. Write the label from what the testset compares, and probe the claim the label
  makes (C3, the Hamiltonian and Lagrangian networks' package)
- a `KNOWN_ISSUES.md` entry that attributes a `core` file's budget overrun to the branch: the file's
  time follows the machine's load, so the entry needs a paired measurement of the same file on a tree
  of `origin/main` and on the branch, each run alone from a cold process. Without it the entry
  records the load, and the verifier can only call it unverified (C3, the Hamiltonian and Lagrangian
  networks' package)
- **a post-PASS fix committed on top of the release commit:** the tip is then no longer
  `Release <version>`, and a spec clause that reads the last commit — subject, `1 1` numstat in two
  files, a heading date equal to the commit date — fails on the head the pull request carries,
  although the release commit met it when it was pushed. `record_head.sh` showed it only when the
  dispatcher reran the gate on the new head. Put the fix beneath the release commit on
  `<branch>-recut`: keep the content commits, add the fix as one commit, and cherry-pick the release
  commit last, so its author date and the heading keep their day (P51 finish,
  *Rewrite the reduced basis packages*; now a plan-wide rule in that plan's §L)
- **a part's file list that excludes a page the branch makes false:** `docs/src/paper.md` counted
  "Four scripts in `scripts/`" and the branch added a fifth, and no clause saw it because the list
  owned `scripts/` alone. Read every page that counts, lists or tabulates what the diff adds, and
  put it in the part's files (P39, *Rewrite the reduced basis packages*)
- **a docstring `@extref` link where the docs define no `DocumenterInterLinks`:** Documenter 1.19's
  `XREF_REGEX` matches only `@ref`, so `[`f`](@extref)` falls through to the local-file path, and
  `makedocs` stops with `invalid local link/image: file does not exist` and `[:cross_references]`.
  A build that merely warns on the base fails here, because one unresolved link is an error. Write
  the name in plain backticks, or give `docs/make.jl` the plugin (P39 round 1,
  *Rewrite the reduced basis packages*)
- **a Markdown file under `docs/src/` that a page reads in and that no `pages` entry names:**
  Documenter builds every `.md` below `docs/src/` as a page of its own unless `makedocs` sets
  `pagesonly = true`, so a table that a page includes with `Markdown.parse` from `docs/src/assets/`
  also appears as `assets/<name>.html`, or as `assets/<name>/index.html` with `prettyurls`,
  reachable by its URL and from no menu, and the build passes. Write such a fragment outside
  `docs/src/`, or give it another extension, and list `docs/build/` after a local build for an
  `.html` that no `pages` entry names (I3b round 1, the plan that revives the multisymplectic
  package)
- **a text fix that generalises from the one instance it verified to its neighbours:** the sentence
  said `--seed` names the run "like every other option here", and of the four neighbours it named
  only the seed did. Read the source of every claim a generalising phrase covers — `run_id(o)` named
  six options and none of those four — and write the list out instead of "every other" (P39 verify 3,
  *Rewrite the reduced basis packages*)
- **a clause met through a term outside the quantity the clause names:** the clause asked that
  reconstruction plus a cross-modal loss fall to half its value after initialisation, and the script
  asserted on its own training loss, which held a third term. Only the third term fell; the clause's
  sum stayed at 1.0001, because the initialisation already put it at its optimum. Assert on the
  clause's quantity, recomputed from the library's functions, and train on more only beside it
  (H round 1, *Implement multi-modal symplectic autoencoders*)
- **a named mutant whose test the correct code fails as well:** the test asserted that a mutant
  term fails a reduction assertion, and the correct term failed the same assertion in the same
  setting, so the test passed whichever term the code held. Add the contrast: the correct code
  passes the assertion where the mutant fails it. A mutant whose term is zero to round-off makes the
  assertion compare two round-off values; give it a term above round-off beside it (H round 1,
  *Implement multi-modal symplectic autoencoders*)
- **a written output series whose test checks only its length or type:** a run file held the field
  energy, two drift series and a count every step, and the tests read their lengths. Mutants that
  wrote zeros, or another series in place of one, survived. Recompute each written series at a few
  steps from the stored state, by an independent route, and compare values; pick a case where the
  series is not zero (I1 round 1, *Implement multi-modal symplectic autoencoders*)
- **an in-place function whose tests read only its return value:** `f!(out, args...)` writes `out`
  and returns it, and every test compared the returned array with the expected one. Mutants that
  return a correct fresh array and leave `out` wrong, or never write it, survived. Assert
  `f!(out, args...) === out` and compare `out` itself, with `out` prefilled with values the correct
  result does not hold (L3 round 1, *a dynamical low-rank plan*)
- **an allocation bound set far above what the call allocates:** the bound
  `32(nx + nv) r · sizeof(T) + 16384` lay two to three orders of magnitude above the measured
  bytes, so a temporary `nx × r` array that the clause forbids passed it. Count the arrays the call
  allocates, add a fixed allowance for their headers, and check that one more array of the
  forbidden size breaks the bound at every tested size; take the minimum of a few calls (L3 review,
  *a dynamical low-rank plan*)
- **a constant factor of a formula tested only where it equals 1:** the one test of
  $|E_1| = k\,(2/N_x)\,|\cdot|$ used $k = 1$, and every other check was a log slope, which a constant
  factor does not change, so dropping $k$ survived. Give the fixture a value of each factor other
  than 1, with the expected value worked by hand (I1 round 1, *Implement multi-modal symplectic
  autoencoders*)
- **a feature summary outside the part's files that the new feature makes stale:** a part added
  theory pages and diagnostics, and its *Files* named only the docs and the source; the README's
  section on the same area still described the package before the part. Search the README and the
  docs index for the summary of the area that the part extends, and add each hit to the part's
  *Files* or to a named follow-up (F, after the merge, *a Runge–Kutta diagnostics plan*)
- **a quoted number checked against its committed table by a search of the whole page:** a test
  that asserts each quoted value occurs somewhere on its page passes when the value moves to
  another row, or when a row's own cell changes while the same digits stand elsewhere on the page,
  and four mutants of that kind survived. Bind each entry to its row or its sentence: find the row
  by its label, then assert the cell, and assert that each row holds exactly its entries (L2 round
  1, *a remapping benchmark plan*)
- **a cell of a results table that the list of checked entries does not name:** a test that
  iterates over the listed entries cannot see a cell that has no entry, and ten cells of one page
  had none. Add a completeness test that walks every number row of each page and requires an
  entry, a range entry or a whole-row class test for each cell (L2 round 1, *a remapping benchmark
  plan*)
- **a docstring in a test helper after `import SymPyPythonCall`:** the docstring of one helper
  function cost 48 s of load in each test file that includes the helper (a docstring on another
  function 0.1 s, no docstring 0.0 s), so a file looked as if it needed a split to meet a 60 s
  limit. Measure the load of each `include` before a split, and write the documentation of such a
  helper as a `#` comment (P, the build's stale premise, *a Runge–Kutta diagnostics plan*)
- **a branch verifier that rewrites decided wording:** at the finish, the verifier "corrected" a
  phrase that the spec decides verbatim, and a *Done when* clause greps for that phrase, so the
  clause failed; a restore commit and a second verifier pass followed. Pass the decided phrases to
  the verifier as fixed text, and run the clause's grep again after the verifier (NI2d finish,
  *Port the solver consumers to the solver package*)
- **a docstring or comment edit that changes a file's line count:** every `file:line` that
  a document cites below the edit moves, also in a `KNOWN_ISSUES.md` entry that does not yet cite
  an anchor, as the known-issues rule asks. A one-line growth of a
  docstring made four citations of one file stale, and a later rewrap moved them again. After the
  last edit to a cited file, print each cited line with `sed -n '<line>p' <file>` and compare it
  with the entry's claim (NI2c, *Port the solver consumers to the solver package*)
- **a formal statement that is an instance of its source's statement in another setting:** a
  claim anchored a Jacobi failure on a phase space to a theorem that shows the same construction
  failing on `gl(3)`, and the critic read it as a parallel example, not a part of the anchored
  statement. Decide in the spec, for each such claim, whether the instance states its anchor, and
  name the part of the source that stays unformalised (K, *a plan that registers the claims of
  formal project notes*)
- **an allocation check on macOS whose array exceeds `libmalloc`'s 2 MiB large-block cache
  threshold (`2^21` B):** `libmalloc` on macOS arm64 reuses freed large blocks up to 2× larger for
  allocations above 2 MiB, inflating `@allocated` even under a minimum of five warm readings
  (`512 × 512 Float64` at `2 101 248` B and `1024 × 1024 Float32` at `4 194 368` B flaked under GC
  churn while staying flat at `256 × 256`). Keep the measured array at or below 2 MiB and
  stress-test the check under GC churn and larger prior frees (P2 round 1a, *Make the allocation
  checks robust*)
- **a unit test of a minimum-of-`n` allocation helper that spikes only on the first or interior
  reading, or passes no keyword arguments:** a mutant that keeps only the last reading
  (`bytes = @allocated ...`) or drops `; kw...` passes every assertion. Spike on the final reading
  (`n + 1`) as well as an interior reading, and pass required keyword arguments whose values
  control the allocation (P1 and P2 round 1a, *Make the allocation checks robust*)
- **a positive allocation control that relies on compiler-elidable `SubArray` view allocations:** a
  comparison kernel whose only allocations on Julia 1.12 and 1.13 are `@views` column views
  allocates `0` B on Julia 1.14-rc1 and nightly once escape analysis eliminates the views, turning
  the `> 0` control red on newer Julia versions. Use a positive control whose heap allocation
  escapes into a caller-visible reference so no compiler pass can elide it (P1 CI `Julia pre`, the
  optimiser package, *Make the allocation checks robust*)
- **a stateful solver or integrator measured across repeated warm calls without resetting its
  iterate:** running `solve!` or `steps!` six times on the same state converges on the warm-up call
  and runs calls 2–6 from the converged iterate with zero work, or drifts into a failed iterate
  that exits early at `0` B. Reset the mutable state before every measured reading, verify non-zero
  work or state movement, and check that every measured call succeeds (P3 and P22 round 1, the
  solver package and the integrator package, *Make the allocation checks robust*)
- **an allocation-introducing mutant or probe whose allocated array never escapes:**
  `length(Vector{Float64}(undef, 16))` and an unused `Base.inferencebarrier(Vector{Float64}(...))`
  elide or dead-code-eliminate to `0` B on Julia 1.13, causing positive controls to fail or mutants
  to survive as equivalent. Escape the array into a caller-visible `Ref(Float64[])` in test probes,
  and wrap mutant allocations in `Base.donotdelete(...)` (P17 round 1 and P18–P25, *Make the
  allocation checks robust*)
- **a unit test of a minimum-of-`n` allocation helper that checks only a spike on the final reading
  (`n + 1`) and never makes call `n + 1` the sole clean reading:** a mutant that measures only the
  first warm call (running calls `3:(n + 1)` unmeasured) or drops the final call `n + 1` from `min`
  passes a spike-on-last check. Add a spike on the first measured call (`2`) and a case that
  allocates on every measured call except `n + 1`, for both default `n = 5` and an explicit `n > 1`
  (P17 review, *Make the allocation checks robust*)
- **a test-suite migration whose census predates concurrent merges on `origin/main`:** test files
  merged on `main` after the census keep local `@allocated` helpers and make file counts stale.
  Merge `origin/main`, re-grep `test/` for `@allocated` and `@allocations`, and re-derive every
  file and assertion count against the merged tree (P5 and P6 round 1, *Make the allocation checks
  robust*)
- **one rule on a process that several passages state:** a fix of one passage leaves the others with
  the old condition, and each round finds the next one. Before the text, write the table of every
  event against every state, with one outcome per cell; let one passage own the rule, and let the
  others point to it (B round 1 and verify 2, *Find defects before the pull request opens*)
- **a phrase check of a rule text whose phrase leaves out the condition or the verb:** an exchange
  of two routes, or a reversed verb, keeps the phrase and passes. Take the phrase from the condition
  to the outcome (B round 1 and verify 3, *Find defects before the pull request opens*)

## A port of formal proofs

- **a ported Lean file that keeps imports its proofs do not use:** the prototype's imports come
  along, the build passes, and no check reads them. Elaborate the file once without each Mathlib
  import that the spec does not name (B and B2, *a plan that ports a book's Lean prototype*)
- **a ported docstring that states more than its theorem:** the docstring repeats the source's
  hypotheses and conclusions while the statement takes fewer. Read each docstring against its
  binder list, not against the source (F, *a plan that ports a book's Lean prototype*)
- **a findings check that lists the correction numbers it requires:** a findings section that
  omits a correction which a claimed counterexample formalises still passes, because the list
  comes from the spec's prose. Derive the list from the claims' anchors and their
  counterexamples (H, *a plan that ports a book's Lean prototype*)
