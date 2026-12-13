- **Six branches of the pre-push hook and the worktree hook's `GIT_DIR` pin have a case that
  fails when they change.** A branch push whose remote SHA holds a commit that no remote branch
  holds, and a push to `main` that finds a leak, that fails the suite, that sends no commit, that
  sends one commit on an old `main`, or that changes `Project.toml`, each have a case of the
  `profile` part. The `probe:payloads` case of the worktree hook sets a `GIT_DIR` in the caller's
  environment. Each mutant of K112 and K179 is killed, and so is the mutant of K84, which the kit
  case already killed. The three entries leave `KNOWN_ISSUES.md`.
