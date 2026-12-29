- **Allow own-repository `git merge`, `git apply`, `git am`, and `git -C ... cherry-pick` without
  approval prompts.** Remove the 11 static `ask` rules for `git merge --abort`, `git -C * merge ...`,
  and `git -C * cherry-pick *` from `settings/settings.proposal.json` and
  `adapters/opencode/opencode.jsonc`, and enforce repository, branch, and flag safety in
  `hooks/guard/git_writes.py`, `hooks/guard/rm_scope.py`, and `hooks/guard/sandbox_lift.py`.
  Plain single-call `git [-C <dir>]` commands now run without prompts for `cherry-pick`, `apply`,
  and `am` in worktrees and own-organisation checkouts, and for `merge` in worktrees or on
  non-default branches (or plain `--ff-only`, `--no-edit`, or `--abort`) of own-organisation
  checkouts, while keeping `ask` on foreign repositories, default-branch non-fast-forward merges
  outside worktrees, and unsafe patch options (`--unsafe-paths`, `--build-fake-ancestor`, `--exec`,
  out-of-tree `--directory`, and `--no-verify` / `-n` on `am`). Safe `git apply` and `git am`
  options are lifted out of Antigravity's sandbox; standalone `patch` remains unallowed.
