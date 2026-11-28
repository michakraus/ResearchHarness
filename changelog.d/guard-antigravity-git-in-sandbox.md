- **Antigravity's guard refuses a git line that stays in the sandbox, and its reason names the forms
  that run outside it.** The sandbox mounts only the workspace, so git there stops with
  `unable to access '~/.gitconfig': Operation not permitted`; agents then retried with
  `GIT_CONFIG_GLOBAL=/dev/null git …`, which matched no grant, and the app asked the user, or a
  subagent's prompt timed out after 60 s. A top-level part led by `git` in a line that the lift
  keeps inside now gets a `deny` that points to `git -C <repository> …` as the whole command, and
  to `commit -F <file>` for a message with a character that the lift's grammar does not admit.
  `ANTIGRAVITY-DELTA.md` names the form `git -C <repo> …`, and 32 records of the guard corpus move
  from `ask` or `force_ask` to `deny`, with six new records.
