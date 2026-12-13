- **`harness doctor`'s `OpenCode` line gives the version in a session's sandbox.** It runs
  `opencode --version` in the same kind of temporary directory as the `OpenCode config` and
  `OpenCode agents` checks; with the default one the sandbox refused OpenCode's log, and the line
  was always a `SKIP` there.
