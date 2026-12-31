- **Consolidate `cd`/`pushd`/`popd` directory tracking and closed-grammar heredoc extraction.**
  Add stdlib-only `hooks/guard/dir_track.py` (defining `CdMove`, `StackMove`, `cd_move()`,
  `cd_target()`, `pushd_move()`, `popd_move()`, and `resolve_real()`) and reuse it across
  `rm_scope.py`, `no_shell_file_write.py`, `sandbox_semantics.py`, and `git_writes.py`, resolving
  `cd` flags (`-L`, `-P`, `-e`, `-@`, `-q`, `-s`, clusters, and `--`), `pushd --`, and `popd -n`
  (preserving physical `real`-mode resolution for explicit `cd -P`, retaining the prior directory
  alongside the moved target on dialect-dependent `cd` flags `-e`, `-@`, `-q`, and `-s` across
  `no_shell_file_write.py`, `rm_scope.py`, and `sandbox_semantics.py`, retaining the prior
  directory alongside `None` on unknown `cd` forms in `no_shell_file_write.py`, retaining a
  persistent unknown-stack sentinel on stack invalidation and retaining `None` when tracked
  directories overflow `DIRECTORIES` in `sandbox_semantics.py`), failing closed (`None`) on
  `cd -`, `cd -- -`, unknown flags, two-argument zsh `cd old new`, unresolved glob targets
  (`*`, `?`, `[`) in `resolve_real()`, and `cd -L` symlink divergence (`not dest.same(real)`) in
  `real`-mode trackers. Add
  `extract_heredocs(command, *, placeholder=None)` to `hooks/guard/shell.py` (supporting `<<\EOF`
  backslash-escaped identifier delimiters, detecting backslash-continued `<<` operators in
  `last_heredoc()`, splitting strictly on `\n`, and returning `None` on unsupported shell
  constructs), implement `cut_heredocs()` on top of it, and reuse it in
  `hooks/guard/no_shell_file_write.py` (running the unmodified raw scan when closed-grammar
  extraction returns `None`, detecting backslash-continued `<<` across unlexed segment splits,
  retaining both pre-heredoc `cwd`/variable snapshots and live `cd`/assignment updates with
  fail-closed overflow flags once an unparsed heredoc operator appears, and failing closed
  case-insensitively when `python` appears in an unparsed heredoc command, without removing lines
  before scanning) and `hooks/kaimon-note.py`
  (returning the command unchanged when `extract_heredocs()` returns `None`, preventing quoted or
  arithmetic shifts such as `1 << 2` from swallowing following commands).
