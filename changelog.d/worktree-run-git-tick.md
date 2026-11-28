- **The worktree hook stops its running git within 0.25 s of a SIGINT, SIGTERM or SIGHUP.**
  `run_git` waited for git with one wait of 60 s, or 300 s for a fetch, and a signal that landed
  just before that wait's `poll` started reached the hook's handler, and git's process group,
  only when git ended. The hook waits for git in waits of 0.25 s, and a git past its timeout
  still raises the git command's `TimeoutExpired` with the whole timeout. This closes the entry
  that #403 recorded under K222, an ID that an earlier fix had already closed.
