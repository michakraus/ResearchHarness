- **Allow own-repository `git merge`, plain `git apply`, and `git -C ... cherry-pick` without
  approval prompts.** Remove the 11 static `ask` rules for `git merge --abort`, `git -C * merge ...`,
  and `git -C * cherry-pick *` from `settings/settings.proposal.json` and
  `adapters/opencode/opencode.jsonc`, and enforce repository, branch, and option safety in
  `hooks/guard/git_writes.py`, `hooks/guard/rm_scope.py`, and `hooks/guard/sandbox_lift.py`.
  Plain single-call `git [-C <dir>]` commands now run without prompts for `cherry-pick` and plain
  `apply` in worktrees and own-organisation checkouts, and for `merge` in worktrees, on non-default
  branches of own-organisation checkouts, or for `--abort` alone or allowlisted `--ff-only` /
  `--no-edit` merges (`SAFE_MERGE_FLAGS`) in own-organisation checkouts. Foreign repositories outside
  worktrees, other default-branch merges outside worktrees, all `git am` invocations, and `git apply`
  with `--index`, `-3`/`--3way`, `--directory`, `--unsafe-paths`, `--build-fake-ancestor`, or
  `--exec` (including abbreviations and arguments past `--`) still ask. Antigravity's lift check
  lifts safe plain `git apply` options out of its sandbox while keeping `git am` and
  `--index`/`-3`/`--3way`/`--directory`/unsafe `apply` options inside (where `git_kept` denies
  them); standalone `patch` remains unallowed.
