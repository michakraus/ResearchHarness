- **Consolidate `git` global-option and `gh` Cobra/pflag guard parsers and fix `commands_of` cache
  and `GIT_*` selector gaps.** Add stdlib-only `hooks/guard/git_parse.py` (defining canonical
  `GLOBAL_VALUE` with `--config-env`, `--super-prefix`, and `--attr-source`, `ELSEWHERE`,
  `CONFIGURING`, `has_git_selector()`, `parse_global()`, and non-overlapping `git_invocations()`)
  and reuse it across `sandbox_semantics.py`, `rm_scope.py`, `no_blind_stage.py`,
  `agentbox_worktree.py`, `git_archive_output.py`, `git_writes.py`, `git_no_verify.py`, and
  `git_push_delete.py` (leaving `sandbox_lift.py`'s narrower `GIT_GLOBAL` allowlist unchanged).
  Extend inherited `GIT_DIR`, `GIT_WORK_TREE`, and `GIT_COMMON_DIR` selector checks
  (`has_git_selector()`) to `git rm` in `rm_scope.py` and to `git worktree remove --force` and
  `git push --force-with-lease` in `git_writes.py`, and skip overlapping `git` global-option
  headers (`index < covered`, preserving shell-substitution boundaries) in `git_writes.py`,
  `git_no_verify.py`, `git_push_delete.py`, and `agentbox_worktree.py` without gating fail-closed
  argument inspection on `command_index()`. Add stdlib-only `hooks/guard/gh_flags.py` and reuse it
  across `gh_api_writes.py`, `gh_pr_create.py`, and `gh_watch_interval.py`, recognising clustered
  short flags (`-wi 60`, `-wi60`, `-dR val`), `--` option termination, Cobra/pflag
  `--watch=false`/`0`/`f`/`F`/`False`/`FALSE` boolean values and rejection of leading-zero octal
  and oversized (>18-digit) intervals in `gh_watch_interval.py`, and `gh api -i=` unread handling
  in `gh_api_writes.py`.
  Include each `Quoted` token's `quote_at` offset in `hooks/guard/shell.py` `commands_of`'s LRU
  cache key so equal strings with distinct quote positions never collide.
