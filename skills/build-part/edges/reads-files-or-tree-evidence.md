# A tool that reads files or a tree — evidence

Full mechanisms, remedies, and attributions for `reads-files-or-tree.md`. Search by ID (`[RF-NN]`).

- **[RF-01]** a path with a trailing `/`, and `.`
- **[RF-02]** a nested file with the same name as a top-level one, both reached and not reached
- **[RF-03]** a file or a `Project.toml` that is missing
- **[RF-04]** a tool with several output paths whose guard checks only one: a missing second directory fails
  the run after the first file is written, so a failed run still writes (A1 round 1, the move of
  a generated bibliography)
- **[RF-05]** a value read from `git` on the depth-1 checkout of `actions/checkout`, where `git log -- <path>`
  returns HEAD for every path; and the same code in a tree with no `.git` or no `git` (S, *Collect
  the TikZ figures in the figure repository*)
- **[RF-06]** a test that breaks only one of several external calls, so a mutant that silences another one
  survives (S, *Collect the TikZ figures in the figure repository*)
- **[RF-07]** a comment or a string that looks like code
- **[RF-08]** a qualified call (`Module.f`), a macro with a module prefix, and a broadcast call (`f.(x)`)
- **[RF-09]** a short-form definition with a return type or a `where` clause, `f(p)::Bool = …` and
  `f(p::T) where {T} = …`: its head is not a call, so a rule that takes "an assignment whose first
  child is a call" as the definition misses it and reads the whole file as its scope (J4a round 1,
  *Strengthen the Julia coding layer of the harness*)
- **[RF-10]** an order that a test sees only because a hash set happens to hold it: a mutant that drops the
  `sorted` of two keys was caught in about one run in two. Fix the hash seed of the run under test
  and give it enough keys that the set order differs from the sorted one (J7a round 1, *Strengthen
  the Julia coding layer of the harness*)
- **[RF-11]** a second read of state that the first read already holds: `gone()` listed the gate directory,
  then listed it again for the message, so a directory that became unreadable in between gave a
  claim the first read did not support. Compute the answer from the one read (J7a round 1,
  *Strengthen the Julia coding layer of the harness*)
- **[RF-12]** a line number that belongs to another file than the one read
- **[RF-13]** one violation that prints two lines, and many violations that print one
- **[RF-14]** a file name that follows another pattern than the one the rule names, such as `<p>_tests.jl`
  beside `src/<p>.jl` (part B replay)
- **[RF-15]** a line the pattern should match but for indentation or a trailing comment, such as
  `function f end  # note` (part B of the base package)
- **[RF-16]** a pattern with a literal `\n` over a text file that the Windows runner checks out with CRLF
  endings: it matches nothing there, and only the `windows-latest` job goes red (M, *Collect the
  TikZ figures in the figure repository*)
- **[RF-17]** a file read in text mode: Python's universal newlines turn CRLF into LF before a strict check
  sees it, so a CRLF test on a string passes and a CRLF file passes too (D1 round 1, *Unify the
  agent configuration*)
- **[RF-18]** a strict parser that replaces a YAML reader: a lone CR, NUL or another control character, a
  C1 or line-separator character, or a space or tab at the edge of a value, which YAML reads
  differently and the port accepts (D1 verify 2, verify 3 and the verifier, *Unify the agent
  configuration*)
- **[RF-19]** a port whose messages print a parsed value: the source language spells a list, a mapping entry
  and a float its own way (`["a"]` against `Any["a", 1]`, `Pair{Any, Any}(…)`, `1.0e10`), and a
  fixture of strings only shows none of it. Run a differential over the value classes, not only
  the fixtures (P1 round 1, *Make the Harness enforce strict Python*)
- **[RF-20]** a decided edge on a parsed value that the port checks for one node kind only: a YAML 1.1
  conversion recorded for a mapping value and not for a list item or a key. Test the edge in each
  place a value can stand (P1 round 1, *Make the Harness enforce strict Python*)
- **[RF-21]** a malformed configuration file or one that is not UTF-8: a traceback exits 1, which the
  subcommand contract reserves for "changes to make" (D1 round 1, *Unify the agent configuration*)
- **[RF-22]** a well-formed file with a value of the wrong type, such as a list or a table where a string is
  expected: a membership test raises `TypeError`, a traceback that exits 1; check the type before
  the value (Q round 1, *Unify the agent configuration*)
- **[RF-23]** a JSON file nested deeper than the parser reads: `json.loads` raises `RecursionError`, which is
  not a `ValueError`, at a depth of about 1000 on Python 3.11 (P1 round 1, *Publish the harness
  as ResearchHarness*)
- **[RF-24]** an input record whose list is empty: a check written as `all(… for k in keys)` is true on `[]`,
  so the record passes, and the step that the list should limit runs on everything. Check that the
  list is not empty (J8b round 1, *Strengthen the Julia coding layer of the harness*)
- **[RF-25]** two inputs joined by a key, checked in one direction only: every grade names a draw of the
  audit, but a draw of the audit with no grade drops out without a message, and the total counts
  only the draws that it sees. Check the join both ways (J8b round 1, *Strengthen the Julia coding
  layer of the harness*)
- **[RF-26]** a write check that tests only for write access: a target whose bytes stay and whose mode
  changes needs a `chmod`, which needs the owner, not write access (P1 round 1, *Publish the
  harness as ResearchHarness*)
- **[RF-27]** a rule over a directory named by an environment variable, compared as written: a path below
  its real location (`/private/tmp/…` for a `TMPDIR` under `/tmp` on macOS) passes; compare the
  resolved path too (P4 round 1, *Publish the harness as ResearchHarness*)
- **[RF-28]** a fix that changes how a file is read: it can remove a rejection that the old read gave for
  free, such as a lone CR read as a line break (D1 verify 2, *Unify the agent configuration*)
- **[RF-29]** a path the sandbox denies: `Path.is_file()` raises on Python 3.11 and returns `False` on 3.12
  and later, so an `except OSError` around it never runs there; check with `stat()` and test
  with `stat` patched (D1b round 1, *Unify the agent configuration*)
- **[RF-30]** a file mode that the code sets explicitly, tested under the default umask: 022 already gives
  0644, so a case for "a new file is 0644" passes with the explicit mode deleted; run the case
  under a umask of 077 (M round 1, *Unify the agent configuration*)
- **[RF-31]** a finish that quotes a critic's reproducer: the critics' probes live under the home directory,
  so the quoted path is a home path that the leak gate refuses; quote the probe by its file name
  (M finish, *Unify the agent configuration*)
- **[RF-32]** a test literal that spells a home directory with a user name, `/Users/<name>/…`: CI's
  gitleaks rule `home-path` admits only `/Users/me` and `/home/example`, the pre-push hook checks
  a branch with `harness leaks` only, which does not flag it, and the job scans every commit of
  the branch, so a fix at the head does not clear it. Spell `/Users/me` from the first commit (M5
  gate, *Sandbox the agent frontends*)
- **[RF-33]** a new file read in a check of a shell command, placed by its spec in the new check's module: the
  probe case *file-system reads outside paths.py* refuses a read outside `hooks/guard/paths.py`
  that its `READS_ALLOWED` does not list. Put the read in `paths.py`, memoised per process, and
  name it in that module's docstring (M5 round 1, *Sandbox the agent frontends*)
- **[RF-34]** a bound tested only on its refusing side: a case for "nine is refused" and none for "eight is
  accepted" lets a mutant that refuses eight survive (D1b round 1, *Unify the agent
  configuration*)
- **[RF-35]** a rule over a directory tree tested at one depth: a case for `rules/a/x.md` and none for
  `rules/a/b/x.md` lets a mutant that refuses only one level survive (O2 verify 4, *Unify the
  agent configuration*)
- **[RF-36]** a test fixture `HOME` placed directly in the temporary directory: with `TMPDIR` unset, as on a
  Linux CI runner, its parent is `/tmp`, and a rule keyed on the parent of `HOME` changes; put
  `HOME` one level down (E1a round 1, *Publish the harness as ResearchHarness*)
- **[RF-37]** a stub of a system tool that prints the same on every system: a script that branches on the
  system then passes its other system's form too. Make the stub print what that system's tool
  prints, such as the 15-character name of Linux `ps -o comm=` (C1 round 1, *Synchronise the
  machines with chezmoi*)
- **[RF-38]** a test fixture that runs `git` with the caller's environment: inside a git hook, `GIT_DIR`
  names the caller's repository, so the fixture's `init`, `add` and `commit` land there; drop every
  inherited `GIT_*` (E1a round 1, *Publish the harness as ResearchHarness*)
- **[RF-39]** a test of a git hook that links its tools from the PATH: inside a real hook git puts its exec
  path first, and Apple's `git` started from a link to that copy cannot find `git-upload-pack`.
  The test passes in CI and in the suite and fails inside the push; run it once with
  `git --exec-path` first on the PATH (P7, after the merge, *Publish the harness as
  ResearchHarness*)
- **[RF-40]** a guard that turns a reader's failure into a warning: a pre-parse of its own accepts what the
  reader rejects (a UTF-8 BOM), and a list of exception types misses one the reader raises
  (`TypeError` from a list placeholder); wrap the reader's own call, and test each input class
  that reaches it (D2 verify 2 and verify 3, *Unify the agent configuration*)
- **[RF-41]** a guard that matches a command word with one literal space (`startsWith('rtk ')`): a tab or
  several spaces after the word, or white space before it, hides the rest of the command; match
  `\s+` and test a tab (P7 round 1, *Publish the harness as ResearchHarness*)
- **[RF-42]** a new value in a column of fixed width: a name as long as the width runs into the next column,
  and a test that lists only the old, shorter values cannot see it (G1 round 1, *Faster test
  suites for the learning package and the optimiser package*)
- **[RF-43]** a `HOME` before the first install, where a directory that the install creates does not exist
  yet: a dry run that reads it exits before it prints its warnings (N2 round 1, *Unify the agent
  configuration*)
- **[RF-44]** a check over commits that reads only their content: a file name that holds a leak, added by one
  commit and renamed by the next, passes; check the paths a commit adds too (E2 round 1, *Publish
  the harness as ResearchHarness*)
- **[RF-45]** a flag added to a `git` call for one input class (`-m` for a merge, `--root` for the root
  commit), with no case of that class: removing the flag survives (E2 verify 2, *Publish the
  harness as ResearchHarness*)
- **[RF-46]** a base fixture changed under an older mutation case: the case now breaks two rules, so it no
  longer isolates the check it names, and only another case still covers that check. After a
  fixture change, read each mutation case's output for the one line it expects (G4, *Faster test
  suites for the learning package and the optimiser package*)
- **[RF-47]** a case for "the checks count this result as wrong" that restates the accepted values in the
  test: a check that starts to accept the result survives; pass the result through the checks'
  own code (P3 round 1, *Publish the harness as ResearchHarness*)
- **[RF-48]** a refusal of one directory compared by path, even resolved: a case variant on a file system
  that ignores case, and the macOS firmlink below `/System/Volumes/Data`, name the same directory
  and pass; compare by device and inode (C round 1, *Ship the dotfiles kit in the harness*)
- **[RF-49]** a write to a path that holds something other than a regular file or a link: `write_bytes` on a
  FIFO blocks for ever, and a file that cannot be read raises `PermissionError`, a traceback that
  exits 1; check the kind before the open, and turn each `OSError` into the contract's exit 2
  (C round 1, *Ship the dotfiles kit in the harness*)
- **[RF-50]** a directory listed with the shell globs `*/` and `*.ext`: neither matches a name that starts
  with a dot, so a hidden entry is skipped in silence while the text says that every entry is read
  or reported. List with `* .[!.]* ..?*`, state the read set as a closed list in every text, not
  as "every other" with examples, and test one hidden entry, one `..x` entry and one entry outside
  the list at each level, compared with a model of the read set (K1a round 1 and verify 2,
  *Sandbox the agent frontends*)
- **[RF-51]** a name matched without case against a set that holds a reserved exact name: a file
  `Default.store` folds onto the reserved `default` and shadows it. Match the reserved name
  exactly and only the others without case, and test the two names side by side (K1a round 1,
  *Sandbox the agent frontends*)
- **[RF-52]** a file's first line read by a POSIX shell command substitution: `dash` drops a NUL byte in
  silence, so a line with a NUL byte reads as another value. Count the NUL bytes before the read
  and treat such a line as empty or malformed (K1a round 1, *Sandbox the agent frontends*)
- **[RF-53]** a path named in a message that promises one line: a name that ends in or holds a newline splits
  the message. Write the path with `!r`, and test a directory name with a newline (K1b round 1a,
  *Sandbox the agent frontends*)
- **[RF-54]** a path that is read as a directory and holds a regular file: `exists` and `is_dir` differ there,
  and a case without such a file passes either test. Decide what a file at the path gives, and
  test it (K1b round 1b, *Sandbox the agent frontends*)
- **[RF-55]** a list file whose line splits a name from a path at the first white space, read back by a
  launcher that refuses white space in the path: the path holds the home directory, so on a home
  with a space every line is refused. Take the rest of the line as the path, and test a home with
  a space (K2a round 1, *Sandbox the agent frontends*)
- **[RF-56]** a name derived from the last component of a path: `/` and `~/` have an empty last component,
  which gives a name with nothing after its prefix. Refuse such a path, and test `/` and `~/`
  (K2a round 1, *Sandbox the agent frontends*)
- **[RF-57]** a last path component computed two ways: a string split sees `.` in `/.` and `~/.`, while
  `PurePosixPath(...).name` gives `""` and `~`, so a check by the one admits what the name by the
  other refuses. Compute the component once, and test `/.` and `~/.` (K2b round 1, *Sandbox the
  agent frontends*)
- **[RF-58]** a check run as the first stage of a shell pipe: the pipe's status is the last stage's, so a
  translator that reads no output as "all is well" turns a missing or failing check into a pass;
  run the check from the translator and turn its exit status into the answer (G2 round 1, *Add
  the Antigravity frontend*)
- **[RF-59]** a renderer that splits the output of another renderer again: a fence matched as exactly `---`
  misses the `---\r` that the first renderer keeps from a CRLF source, and the whole install
  raises; read the first renderer's parsed values, or accept both fences (G2 round 1, *Add the
  Antigravity frontend*)
- **[RF-60]** an exemption of one entry of a JSON file matched on a joined path string: keys are joined
  unescaped, so a sibling key `kaimon.x` or a top-level key `a.kaimon` matches the prefix too;
  exempt by the entry's place in the parsed object (G3 round 1, *Add the Antigravity frontend*)
- **[RF-61]** a merge into a JSON file that the user also edits: `json.loads` keeps the last of two equal keys,
  so the merge drops the earlier value in silence; collect the keys of each object while it is
  parsed, and exempt the entry that the merge replaces anyway (G3 verify 2 and after it, *Add the
  Antigravity frontend*)
- **[RF-62]** a second parse of the same text for another purpose: the guard of the first parse
  (`RecursionError` → exit 2) does not cover it, and a hook that builds objects lowers the depth
  at which it fails; guard each parse, and test it with the parse patched to raise (G3 verify 3,
  *Add the Antigravity frontend*)
- **[RF-63]** a merge into a file that another program writes, dumped again with the merger's own separators:
  a file that the other program writes minified changes its bytes on every merge, so each install
  reports a change and makes a backup; test a merge of a file that already holds every rule (G5
  round 1, *Add the Antigravity frontend*)
- **[RF-64]** an empty base in a `git diff BASE...HEAD`: git reads `...HEAD` as `HEAD...HEAD`, so the diff is
  empty, a selection of changed paths selects nothing, and the run passes on no evidence. Refuse
  an empty base, and pass `--end-of-options` before a base that starts with `-` (T1 round 1,
  *Make the Harness enforce strict Python*)
- **[RF-65]** an error located by a second walk of the text in another order than the parser's: `json` raises
  a duplicate key at the first object to *close*, and a locator that takes the first repeat in text
  order names the line of an outer object's repeat with the inner key. Mirror the parser's order,
  and test an outer and an inner offence in one text (B1 round 1, *Make the Harness enforce strict
  Python*)
- **[RF-66]** a spec check that reads the standard output of a command whose option sends the lines elsewhere:
  `harness test --log FILE` prints only the `BAD` lines and the summary, so a check that greps the
  part lines from the output fails on every head. Read the option's help before a check rests on
  the output, and grep the file that holds the lines (B3, *Make the Harness enforce strict Python*)
- **[RF-67]** a scan that reads every refusal of a plan as "nothing there": a refusal for another cause, such
  as a `settings.json` that is not JSON, hides a layer that is on disk, and no other check reports
  it. Catch only the refusal that means absence, report every other one, and test a refusal with
  the layer on disk (S1 round 1, *Make the Harness enforce strict Python*)
- **[RF-68]** a spec check that compares files rendered in two scratch directories byte for byte: a rendered
  file names its own directory, so the files differ on every head. Write each directory as one
  placeholder before the compare (S1, *Make the Harness enforce strict Python*)
- **[RF-69]** a spec check that holds a backtick: the check list is delimited by backticks, so the check
  splits into pieces that the shell cannot parse. Match the backtick with `.` in an `-E` pattern
  (S1, *Make the Harness enforce strict Python*)
- **[RF-70]** a spec check that asserts an artifact's presence and its count but not the relation its clause
  names: `d1_files.sh` found the symbolic `@safetestset` line and counted 24 of them, while the
  clause said the line is "in the `slow` group" and the head had it in `core`, above the guard.
  The gate passed on a head that broke its own clause. Compare the line's number with the guard's,
  and run the check on both heads so it is shown to separate them (G round 1, *Revive the
  multisymplectic package*)
- **[RF-71]** **a check that a symbolic link stays inside a tree, on `link dir / readlink` normalised:** it
  keeps the archive's top-level name, which the move renames, so `../../<top>/bin/node` passes.
  Check the invariant — after the move, every link resolves inside the new tree — lexically on
  the target as written, its leading `..` against the link's depth below the tree, in place of the
  resolved check (G5 verify 2, *Synchronise the machines with chezmoi*)
- **[RF-72]** a checker's list of the files that an installer writes, when the part adds a new installed file:
  the checker keeps refusing or ignoring the new file, and no case of the part reads the list. Grep
  every list of installed names for the new file's siblings (E1 round 1, *Make the test suites
  fast without losing scrutiny*)
- **[RF-73]** a second parse of the same text with a stricter parser: `JuliaSyntax.parseall` throws on a
  warning that `Meta.parseall` accepts, so a statement the first parse let through crashes the
  checker where it should report a violation. Give the second parse the first one's tolerance, or
  derive both readings from one tree, and add a case with such a statement (B round 1, *Make the
  test suites fast without losing scrutiny*)
- **[RF-74]** a cleanup of what a failed step made, wrapped in `contextlib.suppress(OSError)`: a directory
  that cannot be removed, such as one of mode 0500 that a sandboxed program left, stays without a
  word, and the next run of the same name is refused as "exists". Keep the first cause as the
  refusal and write one line that names the path and the error (G3c round 1, *Sandbox the agent
  frontends*)
- **[RF-75]** a start-up cleanup that removes a stale directory with `shutil.rmtree`, where an earlier run with
  the same key, such as a reused PID, can have left the user's work there: it deletes that work
  without a message. Remove an empty one, move a non-empty one aside to a new name and write one
  line that names both paths (G3c finish 1, the verifier)
- **[RF-76]** two renames around a step, with an `except` that names only the step's own errors: an `OSError`
  of a program start between them escapes the rename back, so the object stays at the
  intermediate place and the caller gets a traceback. Catch `OSError` with the others, and test a
  program that cannot start between the renames (G3c round 1)
- **[RF-77]** a `finally` that unlinks a path that the run made, where another file can lie at that path, such
  as a directory: the unlink raises and replaces the error that the `try` raised. Refuse such a
  path before the `try`, or keep the first error (G3c round 1)
- **[RF-78]** a recovery text for a state that a routine command destroys: `git worktree repair` brings back a
  worktree that was moved, but once `git worktree prune` or `git gc` has run, the admin entry is
  gone and only the files and the branch remain. Name that command in the text, and give the way
  back after it (G3c verify 3)
- **[RF-79]** a regular expression passed to `awk` through `-v`: `awk` processes the escapes of a `-v`
  value, so gawk turns `\(` into `(`, which the expression reads as a group, and a check that
  looks for a literal `(` fails on a correct tree. Pass the expression through the environment
  and read it as `ENVIRON["re"]`, and run the check once on a tree that must pass (build round 1
  of the integrator package's projection reset, the spec's check script)
- **[RF-80]** an identifier with underscores that a program writes as bare text into a Markdown table:
  Julia's `Markdown`, unlike CommonMark, reads `_on_` in `bump_on_tail` as emphasis and drops the
  underscores, and a check of the numbers does not see it. Escape each underscore or write a code
  span, and compare each rendered cell with its source (O1b, a package of nonlinear integrators;
  E1a verify 3, a kinetic package)
- **[RF-81]** the commit of a run that is read after the run: a commit made meanwhile is then recorded for
  results that it did not produce. Read the commit and the state of the tree before the first
  computation (V1c, a kinetic package)
- **[RF-82]** a reader that stops early on a pipe in a script with `set -o pipefail`: `git show … | awk '{
  print; exit }'` ends `git show` with SIGPIPE when `git show` still writes after `awk` exits, and
  the script then exits with 141 on correct input. A file of many short lines, longer than the
  pipe's buffer, does it; a short file does not, so a test on a short file passes. Let the reader
  take the whole input, such as `awk '!n++'` (E1b, the spec's check script)
- **[RF-83]** **a page that states the selection rule of a source table from the label of its rows:** a row
  `smallest` reads as the smallest count of all paths, but a path that reaches the level at its last
  size alone counts only where no other path reaches the level. The numbers are right and the
  sentence is false, so a check of the page against the table passes. Read the rule in the script
  that writes the table, and search the full table for a row that the stated rule would choose
  instead (E1b round 1, a page that compares two packages)
