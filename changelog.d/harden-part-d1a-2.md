- **Consolidate `cd`/`pushd`/`popd` directory tracking and closed-grammar heredoc extraction.**
  Add stdlib-only `hooks/guard/dir_track.py` (defining `CdMove`, `StackMove`, `cd_move()`,
  `cd_target()`, `pushd_move()`, `popd_move()`, and `resolve_real()`) and reuse it across
  `rm_scope.py`, `no_shell_file_write.py`, `sandbox_semantics.py`, and `git_writes.py`, resolving
  `cd` flags (`-L`, `-P`, `-e`, `-@`, `-q`, `-s`, clusters, and `--`), `pushd --`, and `popd -n`,
  failing closed (`None`) on `cd -`, `cd -- -`, unknown flags, two-argument zsh `cd old new`, and
  `cd -L` symlink divergence (`not dest.same(real)`) in `real`-mode trackers. Add
  `extract_heredocs(command, *, placeholder=None)` to `hooks/guard/shell.py` (supporting `<<\EOF`
  backslash-escaped identifier delimiters, splitting strictly on `\n`, and returning `None` on
  unsupported shell constructs), implement `cut_heredocs()` on top of it, and reuse it in
  `hooks/guard/no_shell_file_write.py` (with non-destructive candidate `python3` heredoc body
  scanning when closed-grammar extraction returns `None`, never removing lines before the raw
  shell-write scan) and `hooks/kaimon-note.py` (preventing quoted shifts such as `1 << 2` from
  swallowing following commands).
