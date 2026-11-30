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
