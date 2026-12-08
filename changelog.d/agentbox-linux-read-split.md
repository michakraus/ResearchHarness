- **On Linux, the broker's session file splits each read path off the write paths below it.**
  srt on Linux binds each `allowRead` path read-only after the `allowWrite` paths, so `~/.local`,
  `~/.cache` and `~/.config` left the frontend's own state below them read-only, and
  `agentbox opencode` stopped with `EROFS` on its log (K230). `worktree.py --listen` now writes
  `<pid>-box.json` with each read path above an existing write path replaced by the entries of
  its directory, split again down to each write path (`box_reads`, `off_writes`); `off_stage`, the
  split of the broker's own profile, is its case of one path. Both leave out each entry that a
  `denyRead` entry inside the split read path covers, such as `~/.claude/backups`, because srt
  binds a read path at or below a denied path back over the deny; a `denyRead` that is no list of
  strings, or a directory of the split that cannot be listed, refuses the broker's start. macOS
  keeps the read list as it is.
  A run where the broker gives no address still uses the frontend's own file, so K230 stays for
  that case.
- **`scripts/probe-agentbox.py` runs on Linux.** There it runs only the frontend probes F1 and
  F4 of each frontend through `agentbox`, the start and the call of Kaimon's `ping`, and refuses
  `--no-model`, which would leave no probe (K229).
