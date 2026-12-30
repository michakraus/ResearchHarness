# A step that runs a user's script — evidence

Full mechanisms, remedies, and attributions for `runs-user-script.md`. Search by ID (`[US-NN]`).

- **[US-01]** a `Module()` built to run the script, which has no `include` and no `eval`: a script that includes
  a helper beside it, or uses `@eval`, fails (E1, *Collect the TikZ figures in the figure repository*)
- **[US-02]** an exception from a nested `include`, which arrives in one `LoadError` per level: an unwrap of
  one level turns an `InterruptException` into the step's own error (E1, verify 2)
- **[US-03]** a keyword that no caller passes, with a layout tuned for its default only (M, *Collect the TikZ
  figures in the figure repository*)
- **[US-04]** a test that matches the captured output of a `Base.julia_cmd()` subprocess: on CI the command
  carries `--color=yes`, so ANSI codes split the text the pattern expects, while a local run with no
  TTY passes. Run the test with `--color=yes` too (C1 fix 2, *Collect the TikZ figures in
  the figure repository*)
- **[US-05]** a selection handed to parallel workers in the order that one input path builds it: the stated
  order holds for a named selection and a group, but `affected` adds the files in the order of the
  diff. Put every path's result in the stated order before the hand-off (I1, *Faster test suites
  for the learning and optimiser packages*)
- **[US-06]** a scratch name keyed on the clock alone, such as a stamp to the second: two runs started
  together share it, and one run removes the other's files. Give each run a `mktempdir` (I1)
- **[US-07]** a child started in a session of its own (`start_new_session=True`, `detach = true`): only the
  path that the parent handles, often SIGINT alone, stops it, so a SIGTERM or SIGHUP of the parent
  leaves it as an orphan that holds no lock and no limit. Pass each signal that the parent receives
  on to the child's process group, and record SIGKILL as a limit (T1 round 1, P3, *Make the
  Harness enforce strict Python*)
- **[US-08]** a test that a killed child is gone, run straight after the box or the suite returns: on macOS
  `kill(-group, 0)` fails for a group that holds only an unreaped zombie, while `kill(pid, 0)`
  still finds the zombie, so the check fails by chance under load. Wait for the reap with a bound,
  as `timedwait(() -> !alive(pid), 5.0)` (P5 critic, *Make the Harness enforce strict Python*)
- **[US-09]** a PID read from a Julia `Process` after a call that yields, such as `close` of a pipe end: a
  program that ends at once is reaped in between, and `getpid` throws `ESRCH`. It failed 2 runs in
  300 on macOS and three cases on the Linux runner. Read the PID straight after `run`, and test a
  program that ends at once in a loop (P5 CI, *Make the Harness enforce strict Python*)
- **[US-10]** a message read from another tool's error text by a marker, tested only on the marker's shortest
  form: JuliaSyntax marks a one-character span `└ ── reason` and a wider one `└────┘ ── reason`,
  so a split at the first `──` keeps part of the marker. Test each form the tool prints, and split
  at the separator with its spaces, ` ── ` (P7 critic, *Make the Harness enforce strict Python*)
- **[US-11]** a signal handler that raises inside a wait on a child: Python's `subprocess.run` then sends the
  child SIGKILL, and a git killed so leaves its `index.lock`, so every later run defers without
  end. Set a flag in the handler, pass the signal on to the running child, let it end, then stop;
  test that no lock is left after a SIGTERM during the child (P2 round 1, *Make the Harness enforce
  strict Python*)
- **[US-12]** a port of a shell script whose program cannot start: the shell printed "not found" and ran the
  next check, but `subprocess.run` raises `OSError`, a traceback past every check and the refusal
  line. Catch `OSError` at each start as a failed check with one line, and test a missing and a
  non-executable program (P2 round 1)
- **[US-13]** a child's output read with `text=True`: Python decodes it as strict UTF-8, so one byte that is
  not UTF-8 gives a `UnicodeDecodeError` traceback, and the child's error lines are lost. Pass
  `errors="replace"`, and test a child that writes such a byte to each stream (G3b round 1,
  *Sandbox the agent frontends*)
- **[US-14]** a command that reads `Path.cwd()`, run from a directory that was removed, such as a worktree
  that the agent removed while it stood in it: `FileNotFoundError` gives a traceback and exit 1,
  which can also be the status of a dry run. Raise the command's own error with one line, and
  test a removed working directory (G3b round 1)
- **[US-15]** a timeout of `subprocess.run` with captured output: the `TimeoutExpired` holds what the child
  wrote so far, and a caller that raises its own error drops it, so the child's last progress line
  never reaches the user. Write `e.stderr` on before the error: it is bytes even with `text=True`,
  and `None` where the child wrote nothing, so decode it with `errors="replace"` (G3b round 1)
- **[US-16]** a CI stub written at the path of a program that the same job then runs for real: the
  stub `exit 0` at the environment's interpreter, made before `bin/harness render`, is an
  interpreter that starts, so `bin/harness` runs on it, every rendered unit is empty, and
  `systemd-analyze` reads each one as masked. Write the stubs after the steps that run the real
  program, and run the changed CI job before the finish (P2 finish, *Make the Harness enforce
  strict Python*)
- **[US-17]** a CI step that pipes its check into `tee`: a step with no `shell:` runs as `bash -e {0}`, without
  pipefail, so the pipe returns the status of `tee` and a failed check passes the job. Set
  `shell: bash`, which adds `-o pipefail`, and run the step on a mutant that fails the check (J4a
  round 1, *Strengthen the Julia coding layer of the harness*)
- **[US-18]** a timeout on a wrapper that starts the real program, such as `srt … -- git …`:
  `subprocess.run` kills only the wrapper, and the program keeps running and writing after the
  caller gave up and cleaned up. Start the wrapper in a session of its own and kill its process
  group on the timeout, or decide the edge in the spec (G3c round 1, *Sandbox the agent
  frontends*)
- **[US-19]** a payload value passed to git as a positional argument, such as a worktree or branch name: git
  reads a value that begins with `-` as an option, so `-f` becomes `--force` and `-m` renames the
  current branch. Refuse a leading `-` where the value enters, before any git runs, and test `-f`,
  `-m` and `--force` (G3d verify 2, *Sandbox the agent frontends*)
- **[US-20]** a guard against a second signal placed in the handler of some of the signals that start a stop:
  a handler that sets `SIG_IGN` passes that disposition on through `exec` to every later child,
  and a stop that a timeout or another signal began is not guarded at all. Block the signals for
  the duration of the stop itself (`signal.pthread_sigmask`) and restore the mask in a `finally`,
  or record the window as a limit. A child started inside the block keeps the mask through `exec`,
  so start no child there; test each pair of first event and second signal (G3d verify 2 and
  finish, *Sandbox the agent frontends*)
