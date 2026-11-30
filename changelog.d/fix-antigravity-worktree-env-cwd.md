- **Antigravity's main agent makes a worktree in the repository that it names.** Its
  `run_command` has no `Cwd`, so the lifted worktree hook line ran in the workspace root, and the
  hook refused it there as no repository. The line takes `-C <repo>` right after `env -i`, which
  the guard still lifts, and `ANTIGRAVITY-DELTA.md` gives that form.
