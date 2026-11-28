- **`harness worktree` passes a Ctrl-C, a SIGTERM or a SIGHUP on to the hook within 0.25 s.** A
  signal that landed just before the wait for the hook's output started did not end that wait, so
  the hook ran on until it ended, up to 480 s; the wait is a series of waits of 0.25 s each, and a
  case of `harness test` holds the signal's handler back until a wait ends.
