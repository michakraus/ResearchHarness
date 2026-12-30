- **Consolidate duplicated guard parsers and close shell cache, heredoc, and git selector gaps.**
  Add stdlib-only `hooks/guard/git_parse.py`, `hooks/guard/dir_track.py`, and
  `hooks/guard/gh_flags.py` so the guard modules share one parser for `git` global options,
  `cd`/`pushd`/`popd` directory tracking, and Cobra/pflag `gh` options, and add a shared quote-
  and comment-aware `extract_heredocs` helper in `hooks/guard/shell.py` reused by
  `hooks/guard/no_shell_file_write.py` and `hooks/kaimon-note.py`. Include `Quoted.quote_at` in
  `shell.commands_of`'s LRU cache key so equal quoted words with different quote offsets never
  collide. Include `--config-env` and `--super-prefix` in `git_parse.GLOBAL_VALUE` across all
  `git` global-option consumers, enforce inherited `GIT_DIR`/`GIT_WORK_TREE`/`GIT_COMMON_DIR`
  approval prompts on `git rm`, `git worktree remove --force`, and `git push --force-with-lease`,
  and skip overlapping `git` words inside global-option headers (`index < covered`) in
  `git_no_verify.py`, `git_push_delete.py`, and `agentbox_worktree.py` (matching `git_writes.py`).
  Support `cd -- <dir>`, `cd -L`/`-P`/`-e`/`-@`/`-q`/`-s` (failing closed on `cd -L` through
  symlinks in `rm_scope` and `sandbox_semantics` while honoring `-L`/`-P` lexical vs physical modes
  and combined clusters), `pushd --`, and fail-closed unknown handling on `cd -`, unknown `cd`
  flags, two-argument zsh `cd old new`, and indexed `pushd`/`popd` rotations. Support clustered
  short flags (`-fi 60`, `-fi60`), `--` option termination, and `--watch=<bool>` parsing in
  `gh_flags.py` across `gh_api_writes.py`, `gh_pr_create.py`, and `gh_watch_interval.py`. Prevent
  commented `# <<EOF` and quoted `1 << 2` from swallowing subsequent lines in
  `no_shell_file_write.py` and `hooks/kaimon-note.py`, fail closed in `shell.extract_heredocs` on
  unsupported shell constructs (taking the strongest verdict across raw text and a conservative
  line-regex fallback in `no_shell_file_write.py`), update the two-argument `cd .scratch/x }`
  corpus entry in `tests/guard/corpus.jsonl` to `ask` (keeping an unbraced-`}` pass case beside
  it), and add regression tests in `hooks/probe.py`.
